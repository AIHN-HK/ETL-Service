"""Remove duplicate chunks from processing pipeline."""
from typing import List
from app.core.logging import logger


class Deduplicator:
    """Remove duplicate chunks from a list."""
    
    def deduplicate(self, chunks: List[str]) -> List[str]:
        """
        Remove duplicates while preserving order.
        
        This is useful when chunking with overlap might create
        identical chunks, or when processing multiple sources.
        
        Args:
            chunks: List of text chunks (may contain duplicates)
            
        Returns:
            List of unique chunks in original order
        """
        if not chunks:
            return []
        
        seen = set()
        unique = []
        
        for chunk in chunks:
            # Normalize chunk for comparison (strip whitespace)
            normalized = chunk.strip()
            
            # Skip empty chunks
            if not normalized:
                continue
            
            # Check if we've seen this chunk before
            if normalized not in seen:
                seen.add(normalized)
                unique.append(chunk)  # Keep original chunk (with original whitespace)
        
        removed_count = len(chunks) - len(unique)
        if removed_count > 0:
            logger.debug(f"Removed {removed_count} duplicate chunks")
        
        return unique
