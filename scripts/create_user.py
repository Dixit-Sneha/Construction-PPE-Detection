"""Provision or update a SiteGuard user account with an Argon2id password hash."""
from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select

from app.core.security import VALID_ROLES, hash_password
from app.db.models import User
from app.db.session import AsyncSessionLocal, init_db


async def upsert_user(
    username: str,
    password: str,
    role: str,
    allowed_camera_ids: list[int] | None = None,
) -> None:
    if role not in VALID_ROLES:
        raise ValueError(f"Role must be one of {VALID_ROLES}")
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")

    await init_db()
    async with AsyncSessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()
        pw_hash = hash_password(password)
        cams_json = json.dumps(allowed_camera_ids) if allowed_camera_ids is not None else None
        if user is None:
            session.add(
                User(
                    username=username,
                    password_hash=pw_hash,
                    role=role,
                    is_active=True,
                    allowed_camera_ids=cams_json,
                )
            )
            action = "Created"
        else:
            user.password_hash = pw_hash
            user.role = role
            user.is_active = True
            user.allowed_camera_ids = cams_json
            action = "Updated"
        await session.commit()
    print(f"{action} user '{username}' with role '{role}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update a SiteGuard user")
    parser.add_argument("--username", required=True)
    parser.add_argument("--role", choices=list(VALID_ROLES), default="supervisor")
    parser.add_argument(
        "--cameras",
        default="",
        help="Optional comma-separated camera IDs to restrict access (e.g. 1,2)",
    )
    args = parser.parse_args()

    password = getpass.getpass(f"Password for {args.username} (min 10 chars): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Error: passwords do not match.", file=sys.stderr)
        raise SystemExit(1)

    cam_ids = [int(x.strip()) for x in args.cameras.split(",") if x.strip()] if args.cameras else None
    asyncio.run(upsert_user(args.username.strip(), password, args.role, cam_ids))


if __name__ == "__main__":
    main()
