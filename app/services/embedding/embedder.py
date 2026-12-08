"""Text embedding service using OpenAI with Bounded Parallelism."""
from abc import ABC, abstractmethod
from typing import List
import asyncio
from openai import AsyncOpenAI
from app.core.config import settings
from app.core.logging import logger
from app.core.exceptions import EmbeddingError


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
        
        try:
            # OpenAI recommends batching inputs in a single request for best performance.
            # However, if the list is huge, we might hit token limits.
            # Strategy: Split into batches (e.g., 20 texts per request) and run batches in parallel.
            BATCH_SIZE = 20
            batches = [texts[i:i + BATCH_SIZE] for i in range(0, len(texts), BATCH_SIZE)]
            
            logger.debug(f"Splitting {len(texts)} texts into {len(batches)} batches for parallel embedding")
            
            async def process_batch(batch_texts):
                async with self.semaphore:  # Buffer Parallel logic: acquire slot
                    response = await self.client.embeddings.create(
                        model=self.model,
                        input=batch_texts,
                    )
                    return [item.embedding for item in response.data]

            # Run all batches concurrently (bounded by semaphore)
            tasks = [process_batch(batch) for batch in batches]
            results = await asyncio.gather(*tasks)
            
            # Flatten results
            embeddings = [emb for batch_result in results for emb in batch_result]
            
            logger.info(f"Generated {len(embeddings)} embeddings successfully")
            return embeddings
            
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {str(e)}")
            raise EmbeddingError(f"Embedding generation failed: {str(e)}") from e
