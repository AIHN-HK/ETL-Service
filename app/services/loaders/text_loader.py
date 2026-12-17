"""Plain text / Markdown loader (.txt, .md), e.g. ready-made transcripts."""
from pathlib import Path

from app.core.exceptions import LoaderError
from app.core.logging import logger
from app.services.loaders.base import Loader


class TextLoader(Loader):
    """Reads a UTF-8 text file (BOM allowed). The usual clean/chunk pipeline runs after it."""

    async def load(self, source: str) -> str:
        path = Path(source)
        if not path.exists():
            raise LoaderError(f"File not found: {path.name}")
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as e:
            raise LoaderError(f"File {path.name} không phải UTF-8") from e
        logger.info(f"Loaded {len(text)} characters from text file: {path.name}")
        return text
