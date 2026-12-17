"""Elasticsearch vector repository implementation."""
from abc import ABC, abstractmethod
from typing import List
from datetime import datetime
from elasticsearch import AsyncElasticsearch, helpers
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


class ElasticsearchVectorRepository(VectorRepository):
    """Elasticsearch implementation of vector repository using Async client and Bulk API."""
    
    def __init__(self):
        self.es = AsyncElasticsearch(settings.ELASTICSEARCH_URL)
        self.index = settings.ELASTICSEARCH_INDEX
        logger.info(f"Initialized Elasticsearch (Async) repository: {settings.ELASTICSEARCH_URL}, index: {self.index}")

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
        Save multiple vectors to Elasticsearch using Bulk API.
        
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
        
        if len(vectors) != len(chunk_ids) != len(texts) != len(chunk_indices):
            raise ValueError("All input lists must have the same length")
        
        created_at = datetime.utcnow().isoformat()
        
        actions = []
        for vector, chunk_id, text, chunk_index in zip(vectors, chunk_ids, texts, chunk_indices):
            doc = VectorDocument(
                chunk_id=chunk_id,
                doc_id=doc_id,
                content=text,
                embedding=vector,
                source_type=source_type,
                chunk_index=chunk_index,
                title=title,
                source=source,
                created_at=datetime.utcnow() # VectorDocument logic handles isoformat if needed, but we pass dict below
            )
            
            # Prepare for bulk insert
            doc_dict = doc.model_dump(exclude_none=True)
            if doc_dict.get("created_at") and isinstance(doc_dict["created_at"], datetime):
                doc_dict["created_at"] = doc_dict["created_at"].isoformat()

            action = {
                "_index": self.index,
                "_id": chunk_id,
                "_source": doc_dict
            }
            actions.append(action)
        
        if actions:
            success_count, errors = await helpers.async_bulk(self.es, actions, raise_on_error=False)
            if errors:
                logger.error(f"Errors during bulk indexing: {errors}")
            logger.info(f"Saved {success_count} chunks to Elasticsearch for doc_id: {doc_id} (Bulk)")
        else:
            logger.warning("No actions to save to Elasticsearch")

    async def search(self, query_vector: List[float], top_k: int) -> List[str]:
        """Search for similar vectors in Elasticsearch using kNN."""
        query = {
            "knn": {
                "field": "embedding",
                "query_vector": query_vector,
                "k": top_k,
                "num_candidates": 100
            }
        }
        response = await self.es.search(index=self.index, body=query)
        return [hit["_source"]["content"] for hit in response["hits"]["hits"]]

    async def close(self):
        """Close the Elasticsearch client."""
        await self.es.close()
