from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.user import USERS_COLLECTION, UserRole
from app.schemas.auth import normalize_email


class DuplicateEmailError(Exception):
    """Raised when attempting to insert a user with an already-registered email."""


class UserRepository:
    """Asynchronous MongoDB repository for the `users` collection."""

    def __init__(self, db: AsyncDatabase) -> None:
        self._collection = db[USERS_COLLECTION]

    async def ensure_indexes(self) -> None:
        """Idempotently create the unique index on normalized email."""
        await self._collection.create_index(
            [("email", ASCENDING)],
            name="uniq_users_email",
            unique=True,
        )

    async def find_by_email(self, email: str) -> dict[str, Any] | None:
        return await self._collection.find_one({"email": normalize_email(email)})

    async def find_by_id(self, user_id: str) -> dict[str, Any] | None:
        try:
            oid = ObjectId(user_id)
        except (InvalidId, TypeError):
            return None
        return await self._collection.find_one({"_id": oid})

    async def create_user(
        self,
        *,
        name: str,
        email: str,
        password_hash: str,
        role: UserRole = UserRole.FAN,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "name": name.strip(),
            "email": normalize_email(email),
            "passwordHash": password_hash,
            "role": role.value,
            "createdAt": datetime.now(timezone.utc),
        }
        try:
            result = await self._collection.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateEmailError("An account with this email already exists.") from exc
        doc["_id"] = result.inserted_id
        return doc
