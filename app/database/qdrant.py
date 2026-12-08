"""Qdrant vector repository implementation."""
from abc import ABC, abstractmethod
from typing import List, Optional
from datetime import datetime
from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams, PointStruct
from app.core.config import settings
from app.schemas.vector_document import VectorDocument
from app.core.logging import logger


class VectorRepository(ABC):
    """Base class for vector repositories."""
    
    @abstractmethod
    async def save_vectors(self, vectors: List[List[float]], ids: List[str], texts: List[str]):
        """Save vectors to the repository."""
        pass
    
    @abstractmethod
    async def search(self, query_vector: List[float], top_k: int) -> List[str]:
        """Search for similar vectors."""
        pass


class QdrantVectorRepository(VectorRepository):
    """Qdrant Cloud implementation of vector repository."""
    
    def __init__(self):
        self.client = QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY,
        )
        self.collection_name = settings.QDRANT_COLLECTION
        self._ensure_collection()
        logger.info(f"Initialized Qdrant repository: {settings.QDRANT_URL}, collection: {self.collection_name}")

    def _ensure_collection(self):
        """Create collection if it doesn't exist."""
        collections = self.client.get_collections().collections
        exists = any(c.name == self.collection_name for c in collections)
        
        if not exists:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=1536,  # text-embedding-3-small dimension
                    distance=Distance.COSINE
                )
            )
            logger.info(f"Created Qdrant collection: {self.collection_name}")

    async def save_vectors(
        self,
        vectors: List[List[float]],
        chunk_ids: List[str],
        texts: List[str],
        doc_id: str,
        source_type: str,
        chunk_indices: List[int] = None,
        title: str = None,
        source: str = None
    ):
        """
        Save multiple vectors to Qdrant.
        
        Args:
            vectors: List of embedding vectors
            chunk_ids: List of unique chunk IDs
            texts: List of chunk texts
            doc_id: Document ID (to link with MongoDB metadata)
            source_type: Type of source file ("pdf", "audio", etc.)
            chunk_indices: Optional list of chunk indices (defaults to 0, 1, 2...)
            title: Optional document title
            source: Optional source file path
        """
        if chunk_indices is None:
            chunk_indices = list(range(len(vectors)))
        
        if len(vectors) != len(chunk_ids) or len(vectors) != len(texts):
            raise ValueError("All input lists must have the same length")
        
        created_at = datetime.utcnow().isoformat()
        
        points = []
        for i, (vector, chunk_id, text, chunk_index) in enumerate(zip(vectors, chunk_ids, texts, chunk_indices)):
            payload = {
                "chunk_id": chunk_id,
                "doc_id": doc_id,
                "content": text,
                "source_type": source_type,
                "chunk_index": chunk_index,
                "title": title,
                "source": source,
                "created_at": created_at
            }
            # Remove None values
            payload = {k: v for k, v in payload.items() if v is not None}
            
            points.append(PointStruct(
                id=chunk_id,  # Use UUID string as point ID
                vector=vector,
                payload=payload
            ))
        
        if points:
            # Qdrant client is sync, but we wrap it for async interface
            self.client.upsert(
                collection_name=self.collection_name,
                points=points
            )
            logger.info(f"Saved {len(points)} chunks to Qdrant for doc_id: {doc_id}")
        else:
            logger.warning("No points to save to Qdrant")

    async def search(self, query_vector: List[float], top_k: int) -> List[str]:
        """Search for similar vectors in Qdrant using cosine similarity."""
        results = self.client.search(
            collection_name=self.collection_name,
            query_vector=query_vector,
            limit=top_k
        )
        return [hit.payload.get("content", "") for hit in results]

    async def close(self):
        """Close the Qdrant client."""
        self.client.close()
