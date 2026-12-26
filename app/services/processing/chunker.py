"""Text chunking for RAG processing."""
from typing import List
from langchain.text_splitter import RecursiveCharacterTextSplitter
from app.core.config import settings
from app.core.logging import logger
from app.core.exceptions import ProcessingError


class Chunker:
    """Split text into smaller chunks for processing."""
    
    def __init__(self, chunk_size: int = None, chunk_overlap: int = None):
        """
        Initialize chunker with configurable size and overlap.
        
        Args:
            chunk_size: Size of each chunk (defaults to config value)
            chunk_overlap: Overlap between chunks (defaults to config value)
        """
        self.chunk_size = chunk_size or settings.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP
        
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be > 0")
        if self.chunk_overlap < 0:
            raise ValueError("chunk_overlap must be >= 0")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be < chunk_size")
        
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=["\n\n", "\n", " ", ""]
        )
        
        logger.debug(f"Initialized Chunker: size={self.chunk_size}, overlap={self.chunk_overlap}")

    def chunk(self, text: str) -> List[str]:
        """
        Split text into chunks.
        
        Args:
            text: Text to chunk
            
        Returns:
            List of text chunks
        """
        if not text or not text.strip():
            return []
        
        if len(text) > settings.MAX_DOCUMENT_CHARS:
            raise ProcessingError("Document character limit exceeded")
        if not text.strip():
            return []
        chunks = self.splitter.split_text(text)
        if len(chunks) > settings.MAX_DOCUMENT_CHUNKS:
            raise ProcessingError("Document chunk limit exceeded")
        logger.debug(f"Split text into {len(chunks)} chunks")
        
        return chunks
