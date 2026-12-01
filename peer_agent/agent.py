import asyncio
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import socket
import time
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import httpx
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class PeerSettings(BaseSettings):
    NODE_NAME: str = socket.gethostname()
    TRUST_ID: str = "default-trust"
    PEER_PORT: int = 8765
    VAULT_DIR: str = "./vault"
    TRUSTWISE_API_URL: str = "http://127.0.0.1:8002"
    MESH_SHARED_SECRET: str = "tw_dev_mesh_secret_change_in_prod"
    BEACON_PORT: int = 47777
    ENABLE_UDP_BEACON: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = PeerSettings()


def get_lan_ip() -> str:
    """Best-effort detection of this PC's active Wi-Fi / LAN IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def verify_transfer_token(token: str, sha256_hash: str, trust_id: str) -> bool:
    try:
        expires_str, signature = token.split(".", 1)
        expires_at = int(expires_str)
    except (ValueError, AttributeError):
        return False
    if time.time() > expires_at:
        return False
    key = settings.MESH_SHARED_SECRET.encode("utf-8")
    payload = f"{sha256_hash}:{trust_id}:{expires_at}".encode("utf-8")
    expected = hmac.new(key, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def vault_path() -> Path:
    path = Path(settings.VAULT_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_vault_hashes() -> list[str]:
    hashes: list[str] = []
    for item in vault_path().iterdir():
        if item.is_file() and not item.name.endswith(".meta.json") and len(item.name) == 64:
            hashes.append(item.name)
    return sorted(hashes)


discovered_lan_peers: dict[str, dict[str, Any]] = {}


def broadcast_lan_presence() -> None:
    """Broadcast this PC's presence & available file hashes over office Wi-Fi (UDP broadcast)."""
    if not settings.ENABLE_UDP_BEACON:
        return
    payload = json.dumps(
        {
            "node_name": settings.NODE_NAME,
            "hostname": socket.gethostname(),
            "trust_id": settings.TRUST_ID,
            "lan_ip": get_lan_ip(),
            "port": settings.PEER_PORT,
            "available_hashes": list_vault_hashes(),
            "ts": int(time.time()),
        }
    ).encode("utf-8")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(payload, ("255.255.255.255", settings.BEACON_PORT))
    except OSError:
        pass


async def _udp_listener_loop() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("", settings.BEACON_PORT))
    except OSError:
        sock.close()
        return
    sock.setblocking(False)
    loop = asyncio.get_running_loop()
    try:
        while True:
            try:
                data, addr = await loop.sock_recvfrom(sock, 65535)
                msg = json.loads(data.decode("utf-8"))
                node_key = f"{msg.get('trust_id')}:{msg.get('node_name')}"
                msg["source_ip"] = addr[0]
                msg["last_seen"] = int(time.time())
                discovered_lan_peers[node_key] = msg
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                await asyncio.sleep(0.5)
    except asyncio.CancelledError:
        sock.close()


async def _beacon_sender_loop() -> None:
    try:
        while True:
            broadcast_lan_presence()
            await asyncio.sleep(15)
    except asyncio.CancelledError:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    vault_path()
    tasks: list[asyncio.Task[Any]] = []
    if settings.ENABLE_UDP_BEACON:
        tasks.append(asyncio.create_task(_udp_listener_loop()))
        tasks.append(asyncio.create_task(_beacon_sender_loop()))
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(
    title=f"TrustWise Peer Agent ({settings.NODE_NAME})",
    version="0.1.0",
    description="Local PC File Vault + Wi-Fi LAN P2P Server. Files never leave the local network.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class PullRequest(BaseModel):
    peer_url: str
    trust_id: str
    token: str
    original_filename: str | None = None
    mime_type: str = "application/octet-stream"


@app.get("/local/status")
async def local_status() -> dict[str, Any]:
    return {
        "node_name": settings.NODE_NAME,
        "trust_id": settings.TRUST_ID,
        "lan_ip": get_lan_ip(),
        "port": settings.PEER_PORT,
        "vault_dir": str(vault_path().resolve()),
        "stored_hashes": list_vault_hashes(),
        "discovered_lan_peers": len(discovered_lan_peers),
    }


@app.get("/local/peers")
async def local_peers() -> list[dict[str, Any]]:
    return [p for p in discovered_lan_peers.values() if p.get("trust_id") == settings.TRUST_ID]


@app.post("/local/upload")
async def local_upload(
    file: UploadFile = File(...),
    title: str = Form(...),
    category: str = Form("GENERAL"),
    uploaded_by: str = Form("Trust Member"),
    trust_id: str = Form(settings.TRUST_ID),
    peer_node_id: str | None = Form(None),
) -> dict[str, Any]:
    """Save file ONLY to this PC's local vault, announce on Wi-Fi, and sync metadata to TrustWise DB."""
    content = await file.read()
    sha256_hash = hashlib.sha256(content).hexdigest()
    target_file = vault_path() / sha256_hash
    target_file.write_bytes(content)

    meta = {
        "original_filename": file.filename or f"{sha256_hash}.bin",
        "mime_type": file.content_type or "application/octet-stream",
        "file_size": len(content),
        "title": title,
        "category": category,
    }
    (vault_path() / f"{sha256_hash}.meta.json").write_text(json.dumps(meta), encoding="utf-8")

    broadcast_lan_presence()

    manifest_registered = False
    if peer_node_id and settings.TRUSTWISE_API_URL:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"{settings.TRUSTWISE_API_URL}/api/v1/documents",
                    json={
                        "trust_id": trust_id,
                        "title": title,
                        "category": category,
                        "original_filename": meta["original_filename"],
                        "mime_type": meta["mime_type"],
                        "file_size": len(content),
                        "sha256_hash": sha256_hash,
                        "uploaded_by": uploaded_by,
                        "peer_node_id": peer_node_id,
                        "local_path_hint": str(target_file),
                    },
                )
                manifest_registered = resp.status_code in (200, 201)
        except httpx.HTTPError:
            manifest_registered = False

    return {
        "status": "saved_locally",
        "sha256_hash": sha256_hash,
        "file_size": len(content),
        "local_path": str(target_file),
        "manifest_registered": manifest_registered,
    }


@app.get("/p2p/files/{sha256_hash}")
async def serve_p2p_file(
    sha256_hash: str,
    token: str = Query(...),
    trust_id: str = Query(settings.TRUST_ID),
):
    """Serve a locally stored file directly over office Wi-Fi to an authorized Trust peer."""
    if not verify_transfer_token(token, sha256_hash, trust_id):
        raise HTTPException(status_code=403, detail="Invalid or expired peer transfer token")

    target_file = vault_path() / sha256_hash
    if not target_file.is_file():
        raise HTTPException(status_code=404, detail="File not present on this peer PC")

    filename = f"{sha256_hash}.bin"
    media_type = "application/octet-stream"
    meta_file = vault_path() / f"{sha256_hash}.meta.json"
    if meta_file.is_file():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        filename = meta.get("original_filename", filename)
        media_type = meta.get("mime_type", media_type)

    return FileResponse(path=target_file, filename=filename, media_type=media_type)


@app.post("/p2p/pull/{sha256_hash}")
async def pull_from_peer(sha256_hash: str, payload: PullRequest) -> dict[str, Any]:
    """Pull a file from another Trust PC over Wi-Fi, verify SHA-256 integrity, and cache locally."""
    url = f"{payload.peer_url.rstrip('/')}/p2p/files/{sha256_hash}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params={"token": payload.token, "trust_id": payload.trust_id})
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Peer returned {resp.status_code}")
        data = resp.content

    actual_hash = hashlib.sha256(data).hexdigest()
    if actual_hash != sha256_hash:
        raise HTTPException(status_code=422, detail="SHA-256 mismatch: file corrupted or tampered on LAN")

    target_file = vault_path() / sha256_hash
    target_file.write_bytes(data)
    meta = {
        "original_filename": payload.original_filename or f"{sha256_hash}.bin",
        "mime_type": payload.mime_type,
        "file_size": len(data),
    }
    (vault_path() / f"{sha256_hash}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    broadcast_lan_presence()

    return {
        "status": "pulled_and_verified",
        "sha256_hash": sha256_hash,
        "file_size": len(data),
        "local_path": str(target_file),
    }

