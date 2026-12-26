"""ETL pipeline: file -> text chunks -> embeddings.

Storage (Mongo record, Qdrant points, status) is handled by DocumentService
(app/services/documents/document_service.py); this class only turns a file into chunks and vectors.
"""
import json
from pathlib import Path
from typing import Dict, List, Optional

from app.services.loaders import Loader, PDFLoader, AudioLoader, DocxLoader, VideoLoader, TextLoader
from app.services.processing import TextCleaner, Chunker, Deduplicator
from app.services.embedding import OpenAIEmbedder, Embedder
from app.core import exceptions
from app.core.config import settings
from app.core.logging import logger


class IngestionService:
    """Load -> Clean -> Chunk -> Deduplicate -> Embed. FAQ JSON: one item = one chunk."""

    def __init__(self, embedder: Optional[Embedder] = None, loaders: Optional[Dict[str, Loader]] = None):
        if loaders is None:
            audio_loader = AudioLoader()
            loaders = {
                "pdf": PDFLoader(),
                "docx": DocxLoader(),
                "text": TextLoader(),
                "audio": audio_loader,
                "video": VideoLoader(),
            }
        self.loaders = loaders
        self.cleaner = TextCleaner()
        self.chunker = Chunker()
        self.deduplicator = Deduplicator()
        self._embedder = embedder
        logger.info("Initialized IngestionService")

    @property
    def embedder(self) -> Embedder:
        # Created lazily so the service can start without an OpenAI key (e.g. health checks).
        if self._embedder is None:
            self._embedder = OpenAIEmbedder()
        return self._embedder

    async def build_chunks(self, source_type: str, path: Path) -> List[str]:
        if not path.exists():
            raise exceptions.LoaderError(f"File not found: {path.name}")
        if source_type == "faq":
            with path.open("rb") as stream:
                raw = stream.read(settings.MAX_DOCUMENT_CHARS + 1)
            if len(raw) > settings.MAX_DOCUMENT_CHARS:
                raise exceptions.ProcessingError("FAQ file exceeds the document byte limit")
            return self._faq_chunks(raw)

        loader = self.loaders.get(source_type)
        if not loader:
            raise exceptions.LoaderError(f"No loader for type: {source_type}")

        text = await loader.load(str(path))
        if len(text) > settings.MAX_DOCUMENT_CHARS:
            raise exceptions.ProcessingError("Extracted text exceeds the document character limit")
        if not text or not text.strip():
            raise exceptions.LoaderError(f"No content extracted from: {path.name}")
        logger.debug(f"Loaded {len(text)} characters from {source_type}")

        cleaned = self.cleaner.clean(text)
        chunks = self.chunker.chunk(cleaned)
        if not chunks:
            raise exceptions.ProcessingError("No chunks created from text")

        unique_chunks = self.deduplicator.deduplicate(chunks)
        logger.debug(f"{len(chunks)} chunks, {len(unique_chunks)} after deduplication")
        return unique_chunks

    @staticmethod
    def _faq_chunks(raw: bytes) -> List[str]:
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as e:
            raise exceptions.LoaderError(f"Invalid JSON file: {e}")
        if not isinstance(data, list):
            raise exceptions.LoaderError("FAQ root must be a list")

        chunks = []
        for item in data:
            if not isinstance(item, dict):
                continue
            question = str(item.get("question", "")).strip()
            answer = str(item.get("answer", "")).strip()
            topic = item.get("topic", "General")
            if question and answer:
                if len(chunks) >= settings.MAX_DOCUMENT_CHUNKS:
                    raise exceptions.ProcessingError("FAQ exceeds the document chunk limit")
                chunks.append(f"Topic: {topic}\nQuestion: {question}\nAnswer: {answer}")
        if not chunks:
            raise exceptions.ProcessingError("No valid FAQ items found")
        logger.info(f"Loaded {len(chunks)} FAQ items")
        return chunks

    async def embed(self, chunks: List[str]) -> List[List[float]]:
        embeddings = await self.embedder.embed(chunks)
        if len(embeddings) != len(chunks):
            raise exceptions.EmbeddingError(f"Embedding count mismatch: {len(embeddings)} != {len(chunks)}")
        return embeddings
