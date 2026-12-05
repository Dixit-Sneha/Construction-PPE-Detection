from __future__ import annotations

import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_security_event
from app.core.config import settings
from app.core.rate_limit import get_client_ip
from app.db.models import Camera, RevokedToken, User
from app.db.session import get_db

ALLOWED_JWT_ALGORITHMS = ("HS256",)
VALID_ROLES = ("admin", "supervisor", "viewer")

# Argon2id password hasher (OWASP recommended parameters)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    subject: str,
    role: str = "viewer",
    user_id: int | None = None,
    allowed_camera_ids: list[int] | None = None,
    jti: str | None = None,
) -> tuple[str, str, datetime]:
    secret = settings.effective_jwt_secret
    if not secret:
        raise RuntimeError("JWT signing secret is not configured.")
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    token_jti = jti or uuid.uuid4().hex
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "jti": token_jti,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "exp": exp,
    }
    if user_id is not None:
        payload["uid"] = user_id
    if allowed_camera_ids is not None:
        payload["cams"] = allowed_camera_ids
    token = jwt.encode(payload, secret, algorithm=settings.JWT_ALGORITHM)
    return token, token_jti, exp


def decode_access_token(token: str) -> dict[str, Any]:
    secret = settings.effective_jwt_secret
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication configuration error",
        )
    try:
        return jwt.decode(
            token,
            secret,
            algorithms=list(ALLOWED_JWT_ALGORITHMS),
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "jti", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc


def _extract_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> tuple[str | None, str]:
    """Return (token, source) where source is 'bearer', 'cookie', or 'none'."""
    if credentials is not None and credentials.scheme.lower() == "bearer" and credentials.credentials:
        return credentials.credentials, "bearer"
    cookie_token = request.cookies.get(settings.COOKIE_NAME)
    if cookie_token:
        return cookie_token, "cookie"
    return None, "none"


def _verify_csrf(request: Request) -> None:
    """Enforce double-submit CSRF token + Origin check for cookie-authenticated mutations."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return

    origin = request.headers.get("origin")
    if (
        origin
        and settings.cors_origins_list
        and "*" not in settings.cors_origins_list
        and origin.rstrip("/") not in {o.rstrip("/") for o in settings.cors_origins_list}
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin request blocked by CSRF policy",
        )

    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    csrf_header = request.headers.get("X-CSRF-Token")
    if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid CSRF token",
        )


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    token, source = _extract_token(request, credentials)

    if token is not None:
        try:
            claims = decode_access_token(token)
        except HTTPException:
            if settings.AUTH_ENABLED:
                log_security_event(
                    "AUTH_INVALID_TOKEN",
                    client_ip=get_client_ip(request),
                    resource=request.url.path,
                    outcome="denied",
                )
                raise
            claims = None

        if claims is not None:
            jti = claims.get("jti", "")
            revoked = await db.get(RevokedToken, jti)
            if revoked is not None:
                log_security_event(
                    "AUTH_REVOKED_TOKEN",
                    actor=str(claims.get("sub", "unknown")),
                    client_ip=get_client_ip(request),
                    resource=request.url.path,
                    outcome="denied",
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session has been revoked. Please sign in again.",
                )

            if source == "cookie":
                _verify_csrf(request)

            # Verify DB user still exists and is active if uid is present
            uid = claims.get("uid")
            if uid is not None:
                db_user = await db.get(User, int(uid))
                if db_user is None or not db_user.is_active:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Account is disabled or unavailable",
                    )
                claims["role"] = db_user.role
                claims["cams"] = (
                    json.loads(db_user.allowed_camera_ids)
                    if db_user.allowed_camera_ids is not None
                    else None
                )

            claims["auth_enabled"] = settings.AUTH_ENABLED
            claims["authenticated"] = True
            claims["auth_source"] = source
            return claims

    if not settings.AUTH_ENABLED:
        return {
            "sub": "dev-mode",
            "role": "admin",
            "uid": None,
            "cams": None,
            "auth_enabled": False,
            "authenticated": False,
            "auth_source": "none",
        }

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )


def require_roles(*allowed_roles: str):
    """Server-side RBAC dependency enforcing that the caller holds one of allowed_roles."""

    async def _check_role(
        request: Request,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        role = user.get("role", "none")
        if role not in allowed_roles:
            log_security_event(
                "PERMISSION_DENIED",
                actor=str(user.get("sub", "anonymous")),
                role=str(role),
                client_ip=get_client_ip(request),
                resource=request.url.path,
                outcome="denied",
                detail=f"required={allowed_roles}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return user

    return _check_role


def check_camera_access(user: dict[str, Any], camera: Camera) -> None:
    """Enforce resource-level access control (IDOR protection) for camera objects."""
    if not settings.AUTH_ENABLED or user.get("role") == "admin":
        return

    allowed_cams = user.get("cams")
    if allowed_cams is not None:
        if camera.id not in allowed_cams:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access to this camera resource is not permitted",
            )
        return

    uid = user.get("uid")
    if camera.owner_id is not None and uid is not None and camera.owner_id != int(uid):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to this camera resource is not permitted",
        )


def filter_accessible_cameras(user: dict[str, Any], cameras: list[Camera]) -> list[Camera]:
    if not settings.AUTH_ENABLED or user.get("role") == "admin":
        return cameras
    allowed_cams = user.get("cams")
    uid = user.get("uid")
    visible: list[Camera] = []
    for cam in cameras:
        if allowed_cams is not None:
            if cam.id in allowed_cams:
                visible.append(cam)
        elif cam.owner_id is None or (uid is not None and cam.owner_id == int(uid)):
            visible.append(cam)
    return visible


async def bootstrap_users(session: AsyncSession) -> None:
    """
    Seed configured initial users into the DB with Argon2id hashes if they do not exist.
    Skips any account whose password env var is empty.
    """
    candidates = [
        (settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD, "admin"),
        (settings.SUPERVISOR_USERNAME, settings.SUPERVISOR_PASSWORD, "supervisor"),
        (settings.VIEWER_USERNAME, settings.VIEWER_PASSWORD, "viewer"),
    ]
    for username, password, role in candidates:
        if not username or not password:
            continue
        existing = (
            await session.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()
        if existing is None:
            session.add(
                User(
                    username=username,
                    password_hash=hash_password(password),
                    role=role,
                    is_active=True,
                )
            )
    await session.commit()
