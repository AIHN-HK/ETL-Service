"""Text cleaning and normalization."""
import re
from app.core.logging import logger

_PRIVATE_USE = re.compile("[\ue000-\uf8ff]")


class TextCleaner:
    """Clean and normalize text content (lightweight version for MVP)."""
    
    def clean(self, text: str) -> str:
        """
        Clean text by normalizing whitespace only.
        
        This is a lightweight cleaner that:
        - Normalizes whitespace (multiple spaces/newlines -> single space)
        - Preserves original case, punctuation, and all words
        - Does NOT remove stopwords or lowercase (to preserve information for embedding)
        
        Args:
            text: Raw text to clean
            
        Returns:
            Cleaned text with normalized whitespace
        """
        if not text:
            return ""
        
        # PDF bullet icons come out as Private Use Area glyphs (e.g. U+E12C, U+F0B7): keep them as list dashes
        text = _PRIVATE_USE.sub(' - ', text)

        # Normalize whitespace: multiple spaces/newlines/tabs -> single space
        text = re.sub(r'\s+', ' ', text)
        
        # Strip leading/trailing whitespace
        text = text.strip()
        
        return text
