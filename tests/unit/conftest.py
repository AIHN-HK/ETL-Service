"""In-memory fakes for Mongo, Qdrant, loaders and embeddings; the rest of the stack is real."""
import hashlib
import math
import os
from pathlib import Path
from typing import List

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("OPENAI_API_KEY", "test")

from app.core.config import settings  # noqa: E402
from app.core.exceptions import DuplicateDocumentError, LoaderError  # noqa: E402
from app.database import DocumentRepository, VectorRepository  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.document import Document, utcnow  # noqa: E402
from app.services.documents import DocumentService  # noqa: E402
from app.services.embedding import Embedder  # noqa: E402
from app.services.ingestion import IngestionService  # noqa: E402
from app.services.loaders import Loader, TextLoader  # noqa: E402

KEY = "test-internal-key"
DIM = 32


class FakeDocs(DocumentRepository):
    def __init__(self):
        self.rows: dict[str, Document] = {}

    async def ensure_indexes(self):
        pass

    async def insert(self, doc):
        if any(d.file.sha256 == doc.file.sha256 for d in self.rows.values()):
            raise DuplicateDocumentError(None)
        self.rows[doc.id] = doc.model_copy(deep=True)

    async def get(self, doc_id):
        d = self.rows.get(doc_id)
        return d.model_copy(deep=True) if d else None

    async def find_by_sha256(self, sha256):
        return next((d.model_copy(deep=True) for d in self.rows.values() if d.file.sha256 == sha256), None)

    async def list(self, *, status=None, category=None, source_type=None, q=None, page=1, size=20):
        items = [d for d in self.rows.values()
                 if (not status or d.status == status) and (not category or d.category == category)
                 and (not source_type or d.source_type == source_type)
                 and (not q or q.lower() in d.title.lower())]
        items.sort(key=lambda d: d.created_at, reverse=True)
        return [d.model_copy(deep=True) for d in items[(page - 1) * size: page * size]], len(items)

    async def update(self, doc_id, fields, *, only_if_status=None):
        d = self.rows.get(doc_id)
        if not d or (only_if_status is not None and d.status not in only_if_status):
            return None
        self.rows[doc_id] = d.model_copy(update={**fields, "updated_at": utcnow()})
        return self.rows[doc_id].model_copy(deep=True)

    async def delete(self, doc_id, *, only_if_status):
        if doc_id not in self.rows or self.rows[doc_id].status != only_if_status:
            return False
        return self.rows.pop(doc_id, None) is not None

    async def fail_stale_processing(self, reason, *, before):
        n = 0
        for k, d in list(self.rows.items()):
            if d.status == "processing" and d.updated_at < before:
                self.rows[k] = d.model_copy(update={"status": "failed", "error": reason, "chunks_count": 0})
                n += 1
        return n

    async def stats(self):
        def count(field):
            out = {}
            for d in self.rows.values():
                out[getattr(d, field)] = out.get(getattr(d, field), 0) + 1
            return out
        return {"documents": len(self.rows), "chunks": sum(d.chunks_count for d in self.rows.values()),
                "by_status": count("status"), "by_category": count("category"),
                "by_source_type": count("source_type")}

    async def ping(self):
        return True


class FakeVectors(VectorRepository):
    def __init__(self):
        self.points: dict[str, dict] = {}  # chunk_id -> {"vector", "payload"}

    async def ensure_collection(self):
        pass

    async def upsert_chunks(self, doc_id, chunk_ids, texts, vectors, payload):
        for i, (cid, text, vec) in enumerate(zip(chunk_ids, texts, vectors)):
            self.points[cid] = {"vector": vec, "payload": {**payload, "doc_id": doc_id, "chunk_id": cid,
                                                           "chunk_index": i, "content": text}}

    async def delete_by_doc(self, doc_id):
        self.points = {k: p for k, p in self.points.items() if p["payload"]["doc_id"] != doc_id}

    async def set_payload_by_doc(self, doc_id, payload):
        for p in self.points.values():
            if p["payload"]["doc_id"] == doc_id:
                p["payload"].update(payload)

    async def list_chunks(self, doc_id, *, offset, limit):
        return sorted((dict(p["payload"]) for p in self.points.values() if p["payload"]["doc_id"] == doc_id
                       and offset <= p["payload"]["chunk_index"] < offset + limit),
                      key=lambda p: p["chunk_index"])

    async def search(self, vector, top_k, filters):
        def cos(a, b):
            na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
            return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0
        hits = [{**p["payload"], "score": cos(vector, p["vector"])} for p in self.points.values()
                if all(p["payload"].get(k) == v for k, v in filters.items() if v)]
        return sorted(hits, key=lambda h: h["score"], reverse=True)[:top_k]

    async def ping(self):
        return True

    def payloads(self, doc_id) -> List[dict]:
        return [p["payload"] for p in self.points.values() if p["payload"]["doc_id"] == doc_id]


class FakeEmbedder(Embedder):
    """Bag-of-words hashed into DIM buckets: same words -> similar vectors."""

    def __init__(self):
        self.calls = 0

    async def embed(self, texts):
        self.calls += 1
        out = []
        for t in texts:
            v = [0.0] * DIM
            for w in t.lower().split():
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1.0
            out.append(v)
        return out


class FakeLoader(Loader):
    """Reads the file as UTF-8 text; content starting with FAIL raises like a broken PDF."""

    async def load(self, source):
        text = Path(source).read_text(encoding="utf-8")
        if text.startswith("FAIL"):
            raise LoaderError("không đọc được file")
        return text


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", KEY)
    docs, vectors = FakeDocs(), FakeVectors()
    loader = FakeLoader()
    pipeline = IngestionService(embedder=FakeEmbedder(),
                                loaders={"pdf": loader, "docx": loader, "audio": loader, "video": loader,
                                         "text": TextLoader()})
    svc = DocumentService(docs=docs, vectors=vectors, pipeline=pipeline, data_dir=tmp_path,
                          max_upload_mb=1, process_concurrency=2)
    return svc


@pytest.fixture
def client(env):
    app = create_app(lambda: env)
    with TestClient(app, headers={"X-Internal-Key": KEY}) as c:
        c.svc = env
        yield c


def upload(client, name="huong-dan.pdf", content="Nghề kế toán làm việc với số liệu.", category="nghe", **form):
    data = {"category": category, **form}
    return client.post("/v1/documents", files={"file": (name, content.encode("utf-8"))}, data=data)
