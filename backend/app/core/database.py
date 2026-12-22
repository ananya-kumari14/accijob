import logging

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import Settings

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages PyMongo Async client lifecycle and connectivity checks."""

    def __init__(self) -> None:
        self.client: AsyncMongoClient | None = None
        self.db: AsyncDatabase | None = None
        self.supports_transactions: bool = False

    async def connect(self, settings: Settings) -> AsyncDatabase:
        self.client = AsyncMongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=5000,
        )
        self.db = self.client[settings.mongodb_db_name]

        # Validate connectivity immediately on startup.
        await self.client.admin.command("ping")

        # Check whether the connected deployment supports multi-document transactions.
        try:
            hello = await self.client.admin.command("hello")
            is_replica_set = bool(hello.get("setName"))
            is_mongos = hello.get("msg") == "isdbgrid"
            self.supports_transactions = is_replica_set or is_mongos
            if not self.supports_transactions:
                logger.warning(
                    "Connected MongoDB deployment is NOT a replica set or mongos. "
                    "Multi-document transactions required by future phases will fail."
                )
        except PyMongoError as exc:
            logger.warning("Could not inspect MongoDB topology for transaction support: %s", exc)
            self.supports_transactions = False

        logger.info(
            "Connected to MongoDB database '%s' (transactions_supported=%s).",
            settings.mongodb_db_name,
            self.supports_transactions,
        )
        return self.db

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()
            self.client = None
            self.db = None
            logger.info("Closed MongoDB connection.")


db_manager = DatabaseManager()
