import hashlib
import hmac
import time

from app.core.config import settings


def create_peer_transfer_token(
    sha256_hash: str,
    trust_id: str,
    ttl_seconds: int | None = None,
    secret: str | None = None,
) -> tuple[str, int]:
    """Create a short-lived HMAC-SHA256 token authorizing a LAN peer transfer."""
    ttl = ttl_seconds if ttl_seconds is not None else settings.TRANSFER_TOKEN_TTL_SECONDS
    expires_at = int(time.time()) + ttl
    key = (secret or settings.MESH_SHARED_SECRET).encode("utf-8")
    payload = f"{sha256_hash}:{trust_id}:{expires_at}".encode("utf-8")
    signature = hmac.new(key, payload, hashlib.sha256).hexdigest()
    token = f"{expires_at}.{signature}"
    return token, expires_at


def verify_peer_transfer_token(
    token: str,
    sha256_hash: str,
    trust_id: str,
    secret: str | None = None,
) -> bool:
    """Verify an HMAC-SHA256 LAN peer transfer token and check expiry."""
    try:
        expires_str, signature = token.split(".", 1)
        expires_at = int(expires_str)
    except (ValueError, AttributeError):
        return False

    if time.time() > expires_at:
        return False

    key = (secret or settings.MESH_SHARED_SECRET).encode("utf-8")
    payload = f"{sha256_hash}:{trust_id}:{expires_at}".encode("utf-8")
    expected = hmac.new(key, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

