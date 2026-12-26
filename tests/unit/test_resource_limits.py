"""Resource limits: local fixtures only; subprocess and embedding calls are mocked."""
import asyncio
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from zipfile import ZipFile

import pytest

from app.core.config import settings
from app.core.exceptions import EmbeddingError, LoaderError, ProcessingError
from app.services.embedding.embedder import OpenAIEmbedder, validate_embedding_budget
from app.services.loaders import docx_loader, pdf_loader, media
from app.services.loaders.text_loader import TextLoader
from app.services.processing.chunker import Chunker


@pytest.mark.asyncio
async def test_pdf_page_cap_before_extraction(tmp_path, monkeypatch):
    path = tmp_path / "test.pdf"
    path.touch()
    doc = Mock(page_count=3)
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 2)
    monkeypatch.setattr(pdf_loader.fitz, "open", Mock(return_value=doc))
    with pytest.raises(LoaderError, match="page limit"):
        await pdf_loader.PDFLoader().load(str(path))
    doc.close.assert_called_once()
    assert [call[0] for call in doc.method_calls] == ["close"]


@pytest.mark.asyncio
async def test_docx_expanded_limit_before_parser(tmp_path, monkeypatch):
    path = tmp_path / "test.docx"
    with ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", b"z" * (1024**2 + 1))
    monkeypatch.setattr(settings, "MAX_DOCX_EXPANDED_MB", 1)
    parser = Mock(side_effect=AssertionError("parser must not run"))
    monkeypatch.setattr(docx_loader.docx, "Document", parser)
    with pytest.raises(LoaderError, match="archive limit"):
        await docx_loader.DocxLoader().load(str(path))
    parser.assert_not_called()


@pytest.mark.asyncio
async def test_text_cap_and_chunk_count(tmp_path, monkeypatch):
    path = tmp_path / "test.txt"
    path.write_text("hello world")
    monkeypatch.setattr(settings, "MAX_DOCUMENT_CHARS", 10)
    with pytest.raises(LoaderError, match="character limit"):
        await TextLoader().load(str(path))
    monkeypatch.setattr(settings, "MAX_DOCUMENT_CHUNKS", 1)
    with pytest.raises(ProcessingError, match="chunk limit"):
        Chunker(chunk_size=4, chunk_overlap=1).chunk("abcdefgh")


def test_media_probe_rejects_duration_before_decode(tmp_path, monkeypatch):
    path = tmp_path / "test.mp4"
    path.touch()
    monkeypatch.setattr(settings, "MAX_MEDIA_DURATION_SECONDS", 2)
    run = Mock(return_value=SimpleNamespace(stdout=b"5.0"))
    monkeypatch.setattr(media.subprocess, "run", run)
    with pytest.raises(LoaderError, match="duration limit"):
        media.decode_media(path)
    run.assert_called_once()
    assert run.call_args.args[0][0] == "ffprobe"


@pytest.mark.parametrize("timeout", [False, True])
def test_media_decode_cap_and_cleanup(tmp_path, monkeypatch, timeout):
    path = tmp_path / "test.wav"
    path.touch()
    monkeypatch.setattr(settings, "MAX_MEDIA_DURATION_SECONDS", 1)
    outputs = []

    def run(args, **kwargs):
        assert kwargs["timeout"] == settings.MEDIA_TIMEOUT_SECONDS
        if args[0] == "ffprobe":
            return SimpleNamespace(stdout=b"0.5")
        assert int(args[args.index("-fs") + 1]) == 64000
        output = Path(args[-1])
        outputs.append(output)
        output.write_bytes(b"\0" * 32002)
        if timeout:
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(media.subprocess, "run", run)
    with pytest.raises(LoaderError, match="resource limits" if timeout else "size limit"):
        media.decode_media(path)
    assert len(outputs) == 1 and not outputs[0].parent.exists()


@pytest.mark.asyncio
async def test_embedder_budget_rejected_before_requests(monkeypatch):
    monkeypatch.setattr(settings, "MAX_EMBEDDING_TOKENS", 4)
    monkeypatch.setattr(settings, "MAX_DOCUMENT_CHUNKS", 2)
    embedder = OpenAIEmbedder.__new__(OpenAIEmbedder)
    embedder.client = SimpleNamespace(embeddings=SimpleNamespace(create=AsyncMock()))
    with pytest.raises(EmbeddingError, match="token limit"):
        await embedder.embed(["á", "đồ"])
    with pytest.raises(EmbeddingError, match="chunk limit"):
        validate_embedding_budget(["a", "b", "c"])
    embedder.client.embeddings.create.assert_not_called()


@pytest.mark.asyncio
async def test_embedding_deadline_cancels_batch(monkeypatch):
    monkeypatch.setattr(settings, "EMBEDDING_TIMEOUT_SECONDS", 0.01)
    embedder = OpenAIEmbedder.__new__(OpenAIEmbedder)
    embedder.model = "test"
    embedder.semaphore = asyncio.Semaphore(1)
    cancelled = asyncio.Event()

    async def slow(**kwargs):
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    embedder.client = SimpleNamespace(embeddings=SimpleNamespace(create=slow))
    with pytest.raises(EmbeddingError, match="deadline"):
        await embedder.embed(["small"])
    assert cancelled.is_set()
