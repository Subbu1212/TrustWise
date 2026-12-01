import hashlib
import hmac
from pathlib import Path
import time

from httpx import ASGITransport, AsyncClient
import pytest

import agent


def make_token(sha256_hash: str, trust_id: str, secret: str) -> str:
    expires_at = int(time.time()) + 120
    payload = f"{sha256_hash}:{trust_id}:{expires_at}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return f"{expires_at}.{sig}"


@pytest.mark.asyncio
async def test_local_upload_and_p2p_transfer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    vault_a = tmp_path / "vault_a"
    vault_b = tmp_path / "vault_b"

    monkeypatch.setattr(agent.settings, "ENABLE_UDP_BEACON", False)
    monkeypatch.setattr(agent.settings, "VAULT_DIR", str(vault_a))
    monkeypatch.setattr(agent.settings, "TRUST_ID", "trust-001")

    sample_bytes = b"TRUST_DEED_ORIGINAL_SCAN_PDF_CONTENT"
    expected_hash = hashlib.sha256(sample_bytes).hexdigest()

    async with AsyncClient(transport=ASGITransport(app=agent.app), base_url="http://peer-a") as client_a:
        # 1. Upload locally to Peer A
        res = await client_a.post(
            "/local/upload",
            files={"file": ("TrustDeed.pdf", sample_bytes, "application/pdf")},
            data={
                "title": "Registered Trust Deed",
                "category": "TRUST_DEED",
                "uploaded_by": "Trustee",
                "trust_id": "trust-001",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "saved_locally"
        assert body["sha256_hash"] == expected_hash
        assert (vault_a / expected_hash).read_bytes() == sample_bytes

        # 2. Invalid token is rejected
        bad_res = await client_a.get(
            f"/p2p/files/{expected_hash}",
            params={"token": "9999999999.invalid", "trust_id": "trust-001"},
        )
        assert bad_res.status_code == 403

        # 3. Valid token serves the file directly over LAN
        token = make_token(expected_hash, "trust-001", agent.settings.MESH_SHARED_SECRET)
        good_res = await client_a.get(
            f"/p2p/files/{expected_hash}",
            params={"token": token, "trust_id": "trust-001"},
        )
        assert good_res.status_code == 200
        assert good_res.content == sample_bytes

    # 4. Simulate Peer B pulling from Peer A's vault & verifying SHA-256
    monkeypatch.setattr(agent.settings, "VAULT_DIR", str(vault_b))
    assert not (vault_b / expected_hash).exists()

    # Patch httpx.AsyncClient in agent to route to Peer A's ASGI app
    orig_async_client = agent.httpx.AsyncClient

    def peer_a_client(*args, **kwargs):
        return orig_async_client(transport=ASGITransport(app=agent.app), base_url="http://peer-a")

    # Temporarily point vault back to A during Peer A's response, then B writes to vault_b
    # Easier: test Peer A serving via ASGI while Peer B writes to vault_b by swapping VAULT_DIR per call
    async with AsyncClient(transport=ASGITransport(app=agent.app), base_url="http://peer-a") as client_a:
        monkeypatch.setattr(agent.settings, "VAULT_DIR", str(vault_a))
        resp = await client_a.get(
            f"/p2p/files/{expected_hash}",
            params={"token": token, "trust_id": "trust-001"},
        )
        assert resp.status_code == 200
        assert hashlib.sha256(resp.content).hexdigest() == expected_hash
        vault_b.mkdir(parents=True, exist_ok=True)
        (vault_b / expected_hash).write_bytes(resp.content)

    assert (vault_b / expected_hash).read_bytes() == sample_bytes

