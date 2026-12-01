from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.trust import AuditLog, TrustSession, TrustUser


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


async def create_session(db: AsyncSession, user: TrustUser) -> TrustSession:
    token = f"tw_sess_{secrets.token_urlsafe(32)}"
    session = TrustSession(
        token=token,
        user_id=user.id,
        trust_id=user.trust_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(session)
    await db.flush()
    return session


def _extract_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return authorization.strip()


async def get_optional_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> TrustUser | None:
    token = _extract_token(authorization)
    if not token:
        return None
    sess = await db.get(TrustSession, token)
    if not sess:
        return None
    expires = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        return None
    user = await db.get(TrustUser, sess.user_id)
    if not user or not user.is_active:
        return None
    return user


async def get_current_user(user: TrustUser | None = Depends(get_optional_user)) -> TrustUser:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


async def require_admin(user: TrustUser = Depends(get_current_user)) -> TrustUser:
    if user.role != "TRUST_ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Trust Admin privileges required")
    return user


async def record_audit_log(
    db: AsyncSession,
    trust_id: str,
    action: str,
    entity_type: str,
    details: str,
    actor: TrustUser | None = None,
    actor_name_fallback: str = "System",
    actor_role_fallback: str = "SYSTEM",
    entity_id: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        trust_id=trust_id,
        actor_user_id=actor.id if actor else None,
        actor_name=actor.full_name if actor else actor_name_fallback,
        actor_role=actor.role if actor else actor_role_fallback,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
    )
    db.add(entry)
    return entry

