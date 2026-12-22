import asyncio
import logging
import sys

from app.core.config import get_settings
from app.core.database import DatabaseManager
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.models.user import UserRole
from app.repositories.users import DuplicateEmailError, UserRepository
from app.schemas.auth import normalize_email

logger = logging.getLogger("krikbuzz.seed_admin")


async def seed_admin(
    *,
    email: str,
    name: str,
    password: str,
    user_repo: UserRepository,
) -> str:
    """
    Idempotently create the configured admin account.

    Returns one of: "created", "already_exists", or raises ValueError if an
    existing non-admin account already uses that email (never silently promotes).
    """
    normalized_email = normalize_email(email)
    trimmed_name = name.strip()

    if not normalized_email or "@" not in normalized_email:
        raise ValueError("ADMIN_EMAIL must be a valid email address.")
    if not trimmed_name:
        raise ValueError("ADMIN_NAME must not be empty.")
    if len(password) < 8:
        raise ValueError("ADMIN_PASSWORD must be at least 8 characters long.")

    existing = await user_repo.find_by_email(normalized_email)
    if existing:
        if existing.get("role") == UserRole.ADMIN.value:
            return "already_exists"
        raise ValueError(
            "An existing non-admin account already uses ADMIN_EMAIL. "
            "Refusing to silently promote a fan account."
        )

    password_hash = await hash_password(password)
    try:
        await user_repo.create_user(
            name=trimmed_name,
            email=normalized_email,
            password_hash=password_hash,
            role=UserRole.ADMIN,
        )
        return "created"
    except DuplicateEmailError:
        existing_after = await user_repo.find_by_email(normalized_email)
        if existing_after and existing_after.get("role") == UserRole.ADMIN.value:
            return "already_exists"
        raise ValueError(
            "An existing non-admin account already uses ADMIN_EMAIL. "
            "Refusing to silently promote a fan account."
        )


async def _main() -> int:
    configure_logging()
    settings = get_settings()

    if not settings.admin_email or not settings.admin_name or not settings.admin_password:
        logger.error(
            "ADMIN_EMAIL, ADMIN_NAME, and ADMIN_PASSWORD environment variables are required."
        )
        return 1

    manager = DatabaseManager()
    try:
        db = await manager.connect(settings)
        repo = UserRepository(db)
        await repo.ensure_indexes()
        result = await seed_admin(
            email=settings.admin_email,
            name=settings.admin_name,
            password=settings.admin_password,
            user_repo=repo,
        )
        logger.info("Admin seed result: %s (%s)", result, normalize_email(settings.admin_email))
        return 0
    except ValueError as exc:
        logger.error("Admin seed failed: %s", exc)
        return 1
    finally:
        await manager.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
