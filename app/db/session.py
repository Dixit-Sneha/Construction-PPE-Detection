from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,  # never echo raw SQL/parameters in logs
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


def _add_missing_columns(sync_conn) -> None:
    inspector = inspect(sync_conn)
    tables = set(inspector.get_table_names())
    if "violations" in tables:
        columns = {c["name"] for c in inspector.get_columns("violations")}
        migrations = {
            "track_id": "ALTER TABLE violations ADD COLUMN track_id INTEGER",
            "severity": "ALTER TABLE violations ADD COLUMN severity VARCHAR(20) DEFAULT 'HIGH'",
            "details": "ALTER TABLE violations ADD COLUMN details VARCHAR(500)",
            "resolved_by": "ALTER TABLE violations ADD COLUMN resolved_by VARCHAR(100)",
            "resolution_note": "ALTER TABLE violations ADD COLUMN resolution_note VARCHAR(500)",
        }
        for col, ddl in migrations.items():
            if col not in columns:
                sync_conn.execute(text(ddl))
    if "cameras" in tables:
        cam_cols = {c["name"] for c in inspector.get_columns("cameras")}
        cam_migrations = {
            "owner_id": "ALTER TABLE cameras ADD COLUMN owner_id INTEGER",
            "location": "ALTER TABLE cameras ADD COLUMN location VARCHAR(120)",
            "is_demo": "ALTER TABLE cameras ADD COLUMN is_demo BOOLEAN DEFAULT 0",
            "enabled": "ALTER TABLE cameras ADD COLUMN enabled BOOLEAN DEFAULT 1",
            "operational_status": "ALTER TABLE cameras ADD COLUMN operational_status VARCHAR(24) DEFAULT 'configured'",
            "last_error": "ALTER TABLE cameras ADD COLUMN last_error VARCHAR(500)",
            "last_connected_at": "ALTER TABLE cameras ADD COLUMN last_connected_at DATETIME",
            "timeout_seconds": "ALTER TABLE cameras ADD COLUMN timeout_seconds FLOAT DEFAULT 8.0",
            "encrypted_credentials": "ALTER TABLE cameras ADD COLUMN encrypted_credentials TEXT",
            "metadata_json": "ALTER TABLE cameras ADD COLUMN metadata_json TEXT",
            "updated_at": "ALTER TABLE cameras ADD COLUMN updated_at DATETIME",
        }
        for col, ddl in cam_migrations.items():
            if col not in cam_cols:
                sync_conn.execute(text(ddl))


async def init_db() -> None:
    from app.db.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)
