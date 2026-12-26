"""Text embedding service using OpenAI with Bounded Parallelism."""
from abc import ABC, abstractmethod
from typing import List
import asyncio
from openai import AsyncOpenAI
from app.core.config import settings
from app.core.logging import logger
from app.core.exceptions import EmbeddingError


def validate_embedding_budget(texts: List[str]) -> None:
    if len(texts) > settings.MAX_DOCUMENT_CHUNKS:
        raise EmbeddingError("Document chunk limit exceeded")
    # UTF-8 bytes conservatively bound byte-level BPE tokens without downloading
    # a tokenizer vocabulary at runtime. Reject rather than truncate documents.
    budget = settings.MAX_EMBEDDING_TOKENS
    for text in texts:
        size = len(text.encode("utf-8"))
        budget -= size
        if budget < 0 or size > 8191:
            raise EmbeddingError("Embedding token limit exceeded")


class Embedder(ABC):
    """Base class for embedders."""
    
    @abstractmethod
    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for a list of texts."""
        pass


class OpenAIEmbedder(Embedder):
    """OpenAI embedder using AsyncOpenAI with Semaphore for Bounded Parallelism."""
    
    def __init__(self, concurrency_limit: int = settings.CONCURRENCY_LIMIT):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_embedding_model
        # "Buffer Parallel": Limit the number of concurrent requests to OpenAI
        self.semaphore = asyncio.Semaphore(concurrency_limit)
        logger.info(f"Initialized OpenAI embedder with model: {self.model}, concurrency: {concurrency_limit}")

    async def embed(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for texts using Async OpenAI with parallelism control.
        
        Args:
            texts: List of text strings to embed
            
        Returns:
            List of embedding vectors (list of floats)
        """
        if not texts:
            return []
        
        validate_embedding_budget(texts)

        async def generate():
            embeddings = []
            # One batch at a time per document; semaphore still bounds concurrent jobs.
            for offset in range(0, len(texts), 20):
                async with self.semaphore:
                    response = await self.client.embeddings.create(
                        model=self.model,
                        input=texts[offset:offset + 20],
                    )
                embeddings.extend(item.embedding for item in response.data)
            return embeddings

        try:
            return await asyncio.wait_for(generate(), settings.EMBEDDING_TIMEOUT_SECONDS)
        except asyncio.TimeoutError as e:
            raise EmbeddingError("Embedding deadline exceeded") from e
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {str(e)}")
            raise EmbeddingError(f"Embedding generation failed: {str(e)}") from e
