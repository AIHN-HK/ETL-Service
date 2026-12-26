"""Qdrant vector repository (collection knowledge_vectors, shared with AI-Service).

Each point is one chunk. Payload: doc_id, chunk_id, chunk_index, content, title, source_type,
category, tags, status, created_at. AI-Service filters on status == "published".
"""
from abc import ABC, abstractmethod
from typing import List, Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qm

from app.core.config import settings
from app.core.logging import logger
from app.schemas.document import utcnow

KEYWORD_INDEXES = ("doc_id", "status", "category", "tags", "source_type")


class VectorRepository(ABC):
    """Chunk vectors. Implemented by Qdrant here and by an in-memory fake in tests."""

    @abstractmethod
    async def ensure_collection(self) -> None: ...

    @abstractmethod
    async def upsert_chunks(self, doc_id: str, chunk_ids: List[str], texts: List[str],
                            vectors: List[List[float]], payload: dict) -> None:
        """payload holds the document-level fields copied to every chunk (title, category, ...)."""

    @abstractmethod
    async def delete_by_doc(self, doc_id: str) -> None: ...

    @abstractmethod
    async def set_payload_by_doc(self, doc_id: str, payload: dict) -> None: ...

    @abstractmethod
    async def list_chunks(self, doc_id: str, *, offset: int, limit: int) -> List[dict]:
        """One page of chunk payloads, ordered by chunk_index."""

    @abstractmethod
    async def search(self, vector: List[float], top_k: int, filters: dict) -> List[dict]:
        """filters: field -> exact value (None values ignored). Returns payload + 'score'."""

    @abstractmethod
    async def ping(self) -> bool: ...


def _doc_filter(doc_id: str) -> qm.Filter:
    return qm.Filter(must=[qm.FieldCondition(key="doc_id", match=qm.MatchValue(value=doc_id))])


class QdrantVectorRepository(VectorRepository):
    def __init__(self, url: str = None, api_key: Optional[str] = None, collection: str = None):
        self.client = AsyncQdrantClient(url=url or settings.QDRANT_URL,
                                        api_key=api_key or settings.QDRANT_API_KEY or None,
                                        timeout=30)
        self.collection_name = collection or settings.QDRANT_COLLECTION
        logger.info(f"Qdrant repository: {url or settings.QDRANT_URL}, collection={self.collection_name}")

    async def ensure_collection(self) -> None:
        if not await self.client.collection_exists(self.collection_name):
            await self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=qm.VectorParams(size=settings.EMBEDDING_DIM, distance=qm.Distance.COSINE),
            )
            logger.info(f"Created Qdrant collection: {self.collection_name}")
        info = await self.client.get_collection(self.collection_name)
        existing = set((info.payload_schema or {}).keys())
        for field in KEYWORD_INDEXES:
            if field not in existing:
                await self.client.create_payload_index(
                    self.collection_name, field_name=field, field_schema=qm.PayloadSchemaType.KEYWORD
                )
        if "chunk_index" not in existing:
            await self.client.create_payload_index(
                self.collection_name, field_name="chunk_index", field_schema=qm.PayloadSchemaType.INTEGER
            )

    async def upsert_chunks(self, doc_id, chunk_ids, texts, vectors, payload):
        if not (len(chunk_ids) == len(texts) == len(vectors)):
            raise ValueError("chunk_ids, texts and vectors must have the same length")
        created_at = utcnow().isoformat()
        points = [
            qm.PointStruct(
                id=cid,
                vector=vec,
                payload={**payload, "doc_id": doc_id, "chunk_id": cid, "chunk_index": i,
                         "content": text, "created_at": created_at},
            )
            for i, (cid, text, vec) in enumerate(zip(chunk_ids, texts, vectors))
        ]
        for start in range(0, len(points), 256):
            await self.client.upsert(self.collection_name, points=points[start:start + 256], wait=True)
        logger.info(f"Saved {len(points)} chunks to Qdrant for doc_id={doc_id}")

    async def delete_by_doc(self, doc_id: str) -> None:
        await self.client.delete(
            self.collection_name, points_selector=qm.FilterSelector(filter=_doc_filter(doc_id)), wait=True
        )

    async def set_payload_by_doc(self, doc_id: str, payload: dict) -> None:
        await self.client.set_payload(
            self.collection_name, payload=payload, points=_doc_filter(doc_id), wait=True
        )

    async def list_chunks(self, doc_id: str, *, offset: int, limit: int) -> List[dict]:
        # Scroll offset is a point ID, not a page offset. Indexes are dense and unique per doc.
        flt = _doc_filter(doc_id)
        flt.must.append(qm.FieldCondition(key="chunk_index", range=qm.Range(gte=offset, lt=offset + limit)))
        points, _ = await self.client.scroll(
            self.collection_name, scroll_filter=flt, limit=limit, with_payload=True, with_vectors=False,
        )
        return sorted((p.payload or {} for p in points), key=lambda p: p.get("chunk_index", 0))

    async def search(self, vector, top_k, filters):
        must = [qm.FieldCondition(key=k, match=qm.MatchValue(value=v)) for k, v in filters.items() if v]
        res = await self.client.query_points(
            self.collection_name, query=vector, limit=top_k,
            query_filter=qm.Filter(must=must) if must else None, with_payload=True,
        )
        return [{**(p.payload or {}), "score": p.score} for p in res.points]

    async def ping(self) -> bool:
        try:
            await self.client.get_collections()
            return True
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Qdrant ping failed: {e}")
            return False

    async def close(self) -> None:
        await self.client.close()
