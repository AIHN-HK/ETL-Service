"""
Service for restoring punctuation using OpenAI GPT models.
Implements parallel processing with semaphore control and custom retry logic.
"""
import asyncio
import logging
import os
from pathlib import Path
from typing import List
import time
import math

from openai import AsyncOpenAI
from app.core.config import settings

logger = logging.getLogger(__name__)

class PunctuationRestorer:
    """Restores punctuation and capitalization using LLM."""
    
    def __init__(self, concurrency_limit: int = 5):
        """
        Initialize restorer.
        
        Args:
            concurrency_limit: Max number of concurrent requests to OpenAI.
        """
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = "gpt-4o-mini" # Or gpt-3.5-turbo if 4o-mini not available
        self.semaphore = asyncio.Semaphore(concurrency_limit)
        
        # Load system prompt
        prompt_path = settings.BASE_DIR / "app/prompts/punctuation_restore.md"
        if not prompt_path.exists():
            logger.warning(f"Prompt file not found at {prompt_path}, using default.")
            self.system_prompt = "Restore punctuation and capitalization. Do not change words."
        else:
            with open(prompt_path, "r", encoding="utf-8") as f:
                self.system_prompt = f.read().strip()
                
    async def restore(self, text: str) -> str:
        """
        Restore punctuation for the given text.
        Splits text into chunks if necessary and processes in parallel.
        """
        if not text or not text.strip():
            return ""
            
        # 1. Split text into manageable chunks (max token limit ~4000 chars safe buffer)
        chunks = self._split_text(text, max_chars=4000)
        logger.info(f"Splitting text into {len(chunks)} chunks for punctuation processing.")
        
        # 2. Process chunks in parallel with semaphore
        tasks = [self._process_chunk_with_retry(chunk, i) for i, chunk in enumerate(chunks)]
        results = await asyncio.gather(*tasks)
        
        # 3. Join results
        # Results are already in order because gather preserves order
        restored_text = " ".join(results)
        return restored_text.strip()

    def _split_text(self, text: str, max_chars: int) -> List[str]:
        """Split text into chunks avoiding cutting words."""
        if len(text) <= max_chars:
            return [text]
            
        chunks = []
        current_chunk = []
        current_length = 0
        
        words = text.split()
        for word in words:
            if current_length + len(word) + 1 > max_chars:
                chunks.append(" ".join(current_chunk))
                current_chunk = [word]
                current_length = len(word)
            else:
                current_chunk.append(word)
                current_length += len(word) + 1
        
        if current_chunk:
            chunks.append(" ".join(current_chunk))
            
        return chunks

    async def _process_chunk_with_retry(self, chunk: str, index: int) -> str:
        """Process a single chunk with custom retry logic."""
        async with self.semaphore:
            retries = 0
            max_retries = 3
            backoff = 1.0 # Start with 1s
            
            while retries <= max_retries:
                try:
                    logger.debug(f"Processing punctuation chunk {index} (attempt {retries+1})...")
                    
                    response = await self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {"role": "system", "content": self.system_prompt},
                            {"role": "user", "content": chunk}
                        ],
                        temperature=0.3
                    )
                    
                    content = response.choices[0].message.content
                    return content if content else chunk

                except Exception as e:
                    # Check for rate limit error (usually 429)
                    error_msg = str(e)
                    is_rate_limit = "429" in error_msg or "rate limit" in error_msg.lower()
                    
                    if is_rate_limit and retries < max_retries:
                        sleep_time = backoff * (2 ** retries)
                        logger.warning(f"Rate limit hit for chunk {index}. Retrying in {sleep_time}s...")
                        await asyncio.sleep(sleep_time)
                        retries += 1
                        continue
                    elif retries < max_retries:
                         # Other transient errors
                        logger.warning(f"Error processing chunk {index}: {e}. Retrying...")
                        await asyncio.sleep(1)
                        retries += 1
                    else:
                        logger.error(f"Failed to process chunk {index} after {max_retries} retries: {e}")
                        return chunk # Return original text as fallback

            return chunk
