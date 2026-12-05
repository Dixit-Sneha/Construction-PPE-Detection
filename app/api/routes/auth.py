from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_security_event
from app.core.config import settings
from app.core.rate_limit import get_client_ip, rate_limit
from app.core.security import (
    VALID_ROLES,
    bearer_scheme,
    create_access_token,
    decode_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.db.models import RevokedToken, User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])

# Pre-computed dummy Argon2id hash to prevent username-enumeration timing side channels
_DUMMY_ARGON2_HASH = hash_password("siteguard-timing-pad-not-a-real-secret")


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=256)


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(..., min_length=10, max_length=256)
    role: str = Field("viewer")
    allowed_camera_ids: list[int] | None = None


def _env_fallback_match(username: str, password: str) -> str | None:
    """
    Allow env-configured credentials (when explicitly non-empty) even if DB seeding
    was bypassed (e.g., unit/integration tests overriding get_db with fresh in-memory DB).
    """
    entries = [
        (settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD, "admin"),
        (settings.SUPERVISOR_USERNAME, settings.SUPERVISOR_PASSWORD, "supervisor"),
        (settings.VIEWER_USERNAME, settings.VIEWER_PASSWORD, "viewer"),
    ]
    for cfg_user, cfg_pass, role in entries:
        if (
            cfg_pass
            and secrets.compare_digest(username, cfg_user)
            and secrets.compare_digest(password, cfg_pass)
        ):
            return role
    return None


@router.get("/status")
async def auth_status():
    return {"auth_enabled": settings.AUTH_ENABLED}


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(
        rate_limit(
            "login",
            lambda: settings.LOGIN_RATE_LIMIT_MAX,
            lambda: settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
        )
    ),
):
    username = body.username.strip()
    ip = get_client_ip(request)

    db_user = (
        await db.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()

    authenticated_role: str | None = None
    user_id: int | None = None
    allowed_cams: list[int] | None = None

    if db_user is not None:
        if db_user.is_active and verify_password(body.password, db_user.password_hash):
            authenticated_role = db_user.role
            user_id = db_user.id
            if db_user.allowed_camera_ids is not None:
                allowed_cams = json.loads(db_user.allowed_camera_ids)
    else:
        # Constant-time Argon2id check even when user does not exist, then env fallback
        verify_password(body.password, _DUMMY_ARGON2_HASH)
        authenticated_role = _env_fallback_match(username, body.password)

    if authenticated_role is None:
        log_security_event(
            "LOGIN_FAILURE",
            actor=username,
            client_ip=ip,
            resource="/api/v1/auth/login",
            outcome="failure",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    token, _, _ = create_access_token(
        subject=username,
        role=authenticated_role,
        user_id=user_id,
        allowed_camera_ids=allowed_cams,
    )
    csrf_token = secrets.token_urlsafe(32)

    max_age = settings.JWT_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=max_age,
        path="/",
    )

    log_security_event(
        "LOGIN_SUCCESS",
        actor=username,
        role=authenticated_role,
        client_ip=ip,
        resource="/api/v1/auth/login",
        outcome="success",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": username,
        "role": authenticated_role,
        "expires_in": max_age,
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    ip = get_client_ip(request)
    token = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        token = credentials.credentials
    elif settings.COOKIE_NAME in request.cookies:
        token = request.cookies.get(settings.COOKIE_NAME)

    actor = "anonymous"
    if token:
        try:
            claims = decode_access_token(token)
            jti = claims.get("jti")
            actor = str(claims.get("sub", "anonymous"))
            exp_ts = claims.get("exp")
            expires_at = (
                datetime.fromtimestamp(exp_ts, tz=UTC).replace(tzinfo=None)
                if exp_ts
                else datetime.now(UTC).replace(tzinfo=None)
            )
            if jti and await db.get(RevokedToken, jti) is None:
                db.add(RevokedToken(jti=jti, username=actor, expires_at=expires_at))
                await db.commit()
        except HTTPException:
            pass

    response.delete_cookie(key=settings.COOKIE_NAME, path="/")
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/")
    log_security_event(
        "LOGOUT",
        actor=actor,
        client_ip=ip,
        resource="/api/v1/auth/logout",
        outcome="success",
    )
    return {"status": "logged_out"}


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return {
        "sub": user.get("sub"),
        "role": user.get("role"),
        "uid": user.get("uid"),
        "cams": user.get("cams"),
        "auth_enabled": user.get("auth_enabled", settings.AUTH_ENABLED),
        "authenticated": user.get("authenticated", False),
    }


@router.get("/users")
async def list_users(
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_roles("admin")),
):
    users = (await db.execute(select(User).order_by(User.id.asc()))).scalars().all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "role": u.role,
            "is_active": u.is_active,
            "allowed_camera_ids": json.loads(u.allowed_camera_ids)
            if u.allowed_camera_ids is not None
            else None,
            "created_at": u.created_at,
        }
        for u in users
    ]


@router.post("/users", status_code=201)
async def create_user(
    body: UserCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: dict = Depends(require_roles("admin")),
):
    if body.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Role must be one of {VALID_ROLES}")
    existing = (
        await db.execute(select(User).where(User.username == body.username))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Username already exists")

    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        role=body.role,
        allowed_camera_ids=(
            json.dumps(body.allowed_camera_ids)
            if body.allowed_camera_ids is not None
            else None
        ),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    log_security_event(
        "USER_CREATED",
        actor=str(admin.get("sub")),
        role=str(admin.get("role")),
        client_ip=get_client_ip(request),
        resource=f"user:{user.username}",
        outcome="success",
        detail=f"role={user.role}",
    )
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "is_active": user.is_active,
    }
