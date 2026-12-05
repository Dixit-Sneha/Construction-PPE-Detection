from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import settings, validate_security_config
from app.core.logging import configure_root_logger, get_logger
from app.core.security import decode_access_token
from app.db.models import RevokedToken, User
from app.db.session import get_db

logger = get_logger(__name__)

_CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdn.jsdelivr.net https://unpkg.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "connect-src 'self' ws: wss:; "
    "frame-ancestors 'none'; "
    "object-src 'none'; "
    "base-uri 'self';"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = _CSP_HEADER

        path = request.url.path
        if (
            path == "/"
            or path == "/login"
            or path.endswith((".html", ".js", ".css"))
            or path.startswith(("/api/", "/frames/", "/uploads/"))
        ):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"

        if settings.APP_ENV == "prod":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_root_logger(settings.LOG_LEVEL)
    validate_security_config(settings)
    logger.info("Starting PPE Detection API v3.0 (env=%s)", settings.APP_ENV)

    os.makedirs(settings.FRAMES_DIR, exist_ok=True)
    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)

    from app.core.security import bootstrap_users
    from app.db.session import AsyncSessionLocal, init_db

    await init_db()
    async with AsyncSessionLocal() as session:
        await bootstrap_users(session)
    logger.info("Database initialised")

    from app.core.detector import PPEDetector

    app.state.detector = PPEDetector(
        settings.MODEL_PATH,
        settings.DETECTION_CONFIDENCE,
        backend=settings.INFERENCE_BACKEND,
        onnx_path=settings.ONNX_MODEL_PATH,
    )
    logger.info("Detector ready (backend=%s)", app.state.detector.backend_used)

    app.state.pose_estimator = None
    if settings.ENABLE_POSE:
        from app.core.pose import PoseEstimator

        try:
            app.state.pose_estimator = PoseEstimator(
                settings.POSE_MODEL_PATH,
                settings.POSE_CONFIDENCE,
                backend=settings.INFERENCE_BACKEND,
                onnx_path=settings.POSE_ONNX_MODEL_PATH,
            )
        except Exception as exc:
            logger.warning(
                "Pose model %s unavailable, continuing without pose: %s",
                settings.POSE_MODEL_PATH,
                exc,
            )

    from app.camera.manager import CameraManager

    app.state.camera_manager = CameraManager(app.state.detector, app.state.pose_estimator)
    await app.state.camera_manager.start()
    logger.info("Camera manager started")

    yield

    logger.info("Shutting down camera manager...")
    await app.state.camera_manager.stop()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    show_docs = settings.APP_ENV != "prod" or settings.ENABLE_API_DOCS_IN_PROD
    app = FastAPI(
        title="SiteGuard — Construction Site PPE Compliance & Safety API",
        description="SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring",
        version="3.0.0",
        lifespan=lifespan,
        docs_url="/docs" if show_docs else None,
        redoc_url="/redoc" if show_docs else None,
        openapi_url="/openapi.json" if show_docs else None,
    )

    app.add_middleware(SecurityHeadersMiddleware)

    if settings.APP_ENV in ("prod", "staging"):
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts_list)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )

    @app.exception_handler(Exception)
    async def safe_unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled error during request: %s", type(exc).__name__)
        if settings.APP_ENV == "prod":
            return JSONResponse(status_code=500, content={"detail": "Internal server error"})
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    from app.api.routes.analytics import router as analytics_router
    from app.api.routes.auth import router as auth_router
    from app.api.routes.cameras import router as cameras_router
    from app.api.routes.files import router as files_router
    from app.api.routes.health import router as health_router
    from app.api.routes.inference import router as inference_router
    from app.api.routes.stream import router as stream_router
    from app.api.routes.violations import router as violations_router
    from app.api.routes.zones import router as zones_router

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(cameras_router, prefix="/api/v1")
    app.include_router(zones_router, prefix="/api/v1")
    app.include_router(violations_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(inference_router, prefix="/api/v1")
    app.include_router(stream_router, prefix="/api/v1")
    app.include_router(files_router)

    os.makedirs(settings.FRAMES_DIR, exist_ok=True)
    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)

    async def _has_valid_session_cookie(request: Request, db: AsyncSession) -> bool:
        token = request.cookies.get(settings.COOKIE_NAME)
        if not token:
            return False
        try:
            claims = decode_access_token(token)
        except HTTPException:
            return False
        if await db.get(RevokedToken, claims.get("jti", "")) is not None:
            return False
        uid = claims.get("uid")
        if uid is not None:
            db_user = await db.get(User, int(uid))
            if db_user is None or not db_user.is_active:
                return False
        return True

    @app.get("/login", include_in_schema=False)
    async def login_page(request: Request, db: AsyncSession = Depends(get_db)):
        if settings.AUTH_ENABLED and await _has_valid_session_cookie(request, db):
            return RedirectResponse(
                url="/",
                status_code=302,
                headers={"Cache-Control": "no-store, no-cache, must-revalidate, private"},
            )
        return FileResponse(
            "app/static/login.html",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate, private"},
        )

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    async def dashboard_page(request: Request, db: AsyncSession = Depends(get_db)):
        if settings.AUTH_ENABLED and not await _has_valid_session_cookie(request, db):
            return RedirectResponse(
                url="/login?next=%2F",
                status_code=302,
                headers={"Cache-Control": "no-store, no-cache, must-revalidate, private"},
            )
        return FileResponse(
            "app/static/index.html",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate, private"},
        )

    # Serve static assets (CSS/JS); HTML entrypoints are gated above
    app.mount("/", StaticFiles(directory="app/static", html=True), name="static")

    return app


app = create_app()
