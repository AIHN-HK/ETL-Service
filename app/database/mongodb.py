"""MongoDB repository for CMS documents (db knowledge_ingestion, collection documents)."""
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Iterable, Optional

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.config import settings
from app.core.exceptions import DuplicateDocumentError
from app.core.logging import logger
from app.schemas.document import Document, utcnow


class DocumentRepository(ABC):
    """Storage of document records. Implemented by Mongo here and by an in-memory fake in tests."""

    @abstractmethod
    async def ensure_indexes(self) -> None: ...

    @abstractmethod
    async def insert(self, doc: Document) -> None:
        """Raise DuplicateDocumentError when a document with the same sha256 exists."""

    @abstractmethod
    async def get(self, doc_id: str) -> Optional[Document]: ...

    @abstractmethod
    async def find_by_sha256(self, sha256: str) -> Optional[Document]: ...

    @abstractmethod
    async def list(self, *, status: Optional[str] = None, category: Optional[str] = None,
                   source_type: Optional[str] = None, q: Optional[str] = None,
                   page: int = 1, size: int = 20) -> tuple[list[Document], int]: ...

    @abstractmethod
    async def update(self, doc_id: str, fields: dict, *,
                     only_if_status: Optional[Iterable[str]] = None) -> Optional[Document]:
        """Set fields (and updated_at). With only_if_status, update only when the current status
        is one of them (atomic state transition). Returns the new document, or None if nothing matched."""

    @abstractmethod
    async def delete(self, doc_id: str, *, only_if_status: str) -> bool: ...

    @abstractmethod
    async def fail_stale_processing(self, reason: str, *, before: datetime) -> int:
        """Fail only processing documents last updated before the cutoff."""

    @abstractmethod
    async def stats(self) -> dict: ...

    @abstractmethod
    async def ping(self) -> bool: ...


def _to_mongo(doc: Document) -> dict:
    data = doc.model_dump()
    data["_id"] = data.pop("id")
    return data


def _from_mongo(raw: dict) -> Document:
    raw = dict(raw)
    raw["id"] = str(raw.pop("_id"))
    return Document(**raw)


class MongoDocumentRepository(DocumentRepository):
    def __init__(self, uri: str = None, db_name: str = None, collection: str = None):
        self.client = AsyncIOMotorClient(uri or settings.MONGODB_URI, tz_aware=True,
                                         serverSelectionTimeoutMS=5000)
        self.db = self.client[db_name or settings.MONGO_DB]
        self.col = self.db[collection or settings.MONGO_COLLECTION]
        logger.info(f"Mongo documents repository: db={self.db.name}, collection={self.col.name}")

    async def ensure_indexes(self) -> None:
        await self.col.create_index([("file.sha256", ASCENDING)], unique=True, name="uniq_sha256")
        await self.col.create_index([("status", ASCENDING)], name="status")
        await self.col.create_index([("category", ASCENDING)], name="category")
        await self.col.create_index([("created_at", DESCENDING)], name="created_at")

    async def insert(self, doc: Document) -> None:
        try:
            await self.col.insert_one(_to_mongo(doc))
        except DuplicateKeyError as e:
            existing = await self.find_by_sha256(doc.file.sha256)
            raise DuplicateDocumentError(existing.id if existing else None) from e

    async def get(self, doc_id: str) -> Optional[Document]:
        raw = await self.col.find_one({"_id": doc_id})
        return _from_mongo(raw) if raw else None

    async def find_by_sha256(self, sha256: str) -> Optional[Document]:
        raw = await self.col.find_one({"file.sha256": sha256})
        return _from_mongo(raw) if raw else None

    async def list(self, *, status=None, category=None, source_type=None, q=None, page=1, size=20):
        flt: dict[str, Any] = {}
        if status:
            flt["status"] = status
        if category:
            flt["category"] = category
        if source_type:
            flt["source_type"] = source_type
        if q:
            flt["title"] = {"$regex": re.escape(q), "$options": "i"}
        total = await self.col.count_documents(flt)
        cursor = self.col.find(flt).sort("created_at", DESCENDING).skip((page - 1) * size).limit(size)
        items = [_from_mongo(raw) async for raw in cursor]
        return items, total

    async def update(self, doc_id, fields, *, only_if_status=None):
        flt: dict[str, Any] = {"_id": doc_id}
        if only_if_status is not None:
            flt["status"] = {"$in": list(only_if_status)}
        raw = await self.col.find_one_and_update(
            flt, {"$set": {**fields, "updated_at": utcnow()}}, return_document=ReturnDocument.AFTER
        )
        return _from_mongo(raw) if raw else None

    async def delete(self, doc_id: str, *, only_if_status: str) -> bool:
        res = await self.col.delete_one({"_id": doc_id, "status": only_if_status})
        return res.deleted_count == 1

    async def fail_stale_processing(self, reason: str, *, before: datetime) -> int:
        res = await self.col.update_many(
            {"status": "processing", "updated_at": {"$lt": before}},
            {"$set": {"status": "failed", "error": reason, "chunks_count": 0, "updated_at": utcnow()}},
        )
        return res.modified_count

    async def stats(self) -> dict:
        def group(field: str) -> list:
            return [{"$group": {"_id": f"${field}", "count": {"$sum": 1}}}]

        pipeline = [{"$facet": {
            "by_status": group("status"),
            "by_category": group("category"),
            "by_source_type": group("source_type"),
            "totals": [{"$group": {"_id": None, "documents": {"$sum": 1}, "chunks": {"$sum": "$chunks_count"}}}],
        }}]
        res = (await self.col.aggregate(pipeline).to_list(1))[0]
        to_map = lambda rows: {r["_id"]: r["count"] for r in rows}  # noqa: E731
        totals = res["totals"][0] if res["totals"] else {"documents": 0, "chunks": 0}
        return {
            "documents": totals["documents"],
            "chunks": totals["chunks"],
            "by_status": to_map(res["by_status"]),
            "by_category": to_map(res["by_category"]),
            "by_source_type": to_map(res["by_source_type"]),
        }

    async def ping(self) -> bool:
        try:
            await self.db.command("ping")
            return True
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Mongo ping failed: {e}")
            return False

    def close(self) -> None:
        self.client.close()
