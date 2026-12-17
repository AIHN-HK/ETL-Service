"""CMS document lifecycle on top of the ETL pipeline.

States: processing -> draft | failed ; draft <-> published ; draft/failed/published -reprocess-> processing.
Mongo `documents` holds the record, Qdrant holds one point per chunk with the same status,
data/files/ holds the original upload so a document can be downloaded or reprocessed.
"""
import asyncio
import hashlib
import uuid
from pathlib import Path
from typing import BinaryIO, List, Optional

from app.core.config import CATEGORIES, settings
from app.core.exceptions import (
    DocumentNotFound,
    DuplicateDocumentError,
    FileTooLargeError,
    InvalidInputError,
    InvalidStateError,
    UnsupportedFileError,
)
from app.core.logging import logger
from app.database import DocumentRepository, VectorRepository
from app.schemas.document import (
    EXTENSION_TYPES,
    Document,
    DocumentPatch,
    FileInfo,
    SearchRequest,
    parse_tags,
    utcnow,
)
from app.services.ingestion import IngestionService

STALE_REASON = "Bị ngắt khi service khởi động lại, hãy xử lý lại"
_READ_BLOCK = 1024 * 1024


class DocumentService:
    def __init__(self, docs: DocumentRepository, vectors: VectorRepository,
                 pipeline: IngestionService, data_dir: Path = None,
                 max_upload_mb: int = None, process_concurrency: int = None):
        self.docs = docs
        self.vectors = vectors
        self.pipeline = pipeline
        self.data_dir = Path(data_dir or settings.DATA_DIR)
        self.files_dir = self.data_dir / "files"
        self.max_bytes = (max_upload_mb or settings.MAX_UPLOAD_MB) * 1024 * 1024
        self._sem = asyncio.Semaphore(process_concurrency or settings.PROCESS_CONCURRENCY)

    # ------------------------------------------------------------------ lifecycle

    async def startup(self) -> None:
        """Create indexes and fail jobs that were cut by a restart. Errors are logged, not raised,
        so the service still starts and /health reports what is down."""
        try:
            await self.docs.ensure_indexes()
            n = await self.docs.fail_stale_processing(STALE_REASON)
            if n:
                logger.warning(f"Marked {n} stale 'processing' documents as failed")
        except Exception as e:  # noqa: BLE001
            logger.error(f"Mongo startup failed: {e}")
        try:
            await self.vectors.ensure_collection()
        except Exception as e:  # noqa: BLE001
            logger.error(f"Qdrant startup failed: {e}")

    async def health(self) -> dict:
        mongo, qdrant = await asyncio.gather(self.docs.ping(), self.vectors.ping())
        return {"mongo": mongo, "qdrant": qdrant}

    # ------------------------------------------------------------------ create / process

    async def create_upload(self, *, filename: str, stream: BinaryIO, category: str,
                            title: Optional[str] = None, tags=None, description: str = "") -> Document:
        """Store the upload on disk and create the record in 'processing'.
        The caller schedules process(doc.id) (background task) afterwards."""
        self._check_category(category)
        ext = Path(filename or "").suffix.lower()
        source_type = EXTENSION_TYPES.get(ext)
        if not source_type:
            raise UnsupportedFileError(
                f"Không hỗ trợ đuôi file '{ext or '(trống)'}'", allowed=sorted(EXTENSION_TYPES)
            )

        doc_id = str(uuid.uuid4())
        self.files_dir.mkdir(parents=True, exist_ok=True)
        part = self.files_dir / f"{doc_id}{ext}.part"
        sha, size = hashlib.sha256(), 0
        try:
            with part.open("wb") as out:
                while block := await _read(stream, _READ_BLOCK):
                    size += len(block)
                    if size > self.max_bytes:
                        raise FileTooLargeError(f"File vượt quá {self.max_bytes // (1024 * 1024)} MB")
                    sha.update(block)
                    out.write(block)
            if size == 0:
                raise InvalidInputError("File rỗng")

            digest = sha.hexdigest()
            existing = await self.docs.find_by_sha256(digest)
            if existing:
                raise DuplicateDocumentError(existing.id)

            final = self.files_dir / f"{doc_id}{ext}"
            part.replace(final)
            doc = Document(
                id=doc_id,
                title=(title or "").strip() or Path(filename).stem,
                description=(description or "").strip(),
                source_type=source_type,
                category=category,
                tags=parse_tags(tags),
                status="processing",
                file=FileInfo(name=Path(filename).name, ext=ext, size=size, sha256=digest,
                              path=final.relative_to(self.data_dir).as_posix()),
            )
            try:
                await self.docs.insert(doc)
            except DuplicateDocumentError:
                final.unlink(missing_ok=True)  # lost a race with an identical upload
                raise
            logger.info(f"Uploaded {doc.file.name} as {doc_id} ({source_type}, {size} bytes)")
            return doc
        finally:
            part.unlink(missing_ok=True)

    async def process(self, doc_id: str) -> Optional[Document]:
        """Run the pipeline for a document in 'processing'. Never raises: failures end in 'failed'."""
        async with self._sem:
            doc = await self.docs.get(doc_id)
            if not doc or doc.status != "processing":
                return doc
            try:
                chunks = await self.pipeline.build_chunks(doc.source_type, self._path(doc))
                vectors = await self.pipeline.embed(chunks)
                await self.vectors.delete_by_doc(doc_id)
                await self.vectors.upsert_chunks(
                    doc_id, [str(uuid.uuid4()) for _ in chunks], chunks, vectors,
                    payload=self._chunk_payload(doc, status="draft"),
                )
                done = await self.docs.update(
                    doc_id, {"status": "draft", "error": None, "chunks_count": len(chunks),
                             "processed_at": utcnow()},
                    only_if_status=["processing"],
                )
                logger.info(f"Processed {doc_id}: {len(chunks)} chunks")
                return done
            except Exception as e:  # noqa: BLE001
                logger.exception(f"Processing {doc_id} failed: {e}")
                try:
                    await self.vectors.delete_by_doc(doc_id)
                except Exception:  # noqa: BLE001
                    pass
                return await self.docs.update(
                    doc_id, {"status": "failed", "error": str(e)[:1000] or type(e).__name__,
                             "chunks_count": 0, "processed_at": utcnow()},
                )

    # ------------------------------------------------------------------ read

    async def get(self, doc_id: str) -> Document:
        doc = await self.docs.get(doc_id)
        if not doc:
            raise DocumentNotFound(doc_id)
        return doc

    async def list(self, **filters):
        return await self.docs.list(**filters)

    async def chunks(self, doc_id: str, offset: int = 0, limit: int = 50) -> dict:
        await self.get(doc_id)
        all_chunks = await self.vectors.list_chunks(doc_id)
        items = [
            {"chunk_id": c.get("chunk_id"), "chunk_index": c.get("chunk_index", 0), "content": c.get("content", "")}
            for c in all_chunks[offset:offset + limit]
        ]
        return {"items": items, "total": len(all_chunks), "offset": offset, "limit": limit}

    def file_path(self, doc: Document) -> Path:
        path = self._path(doc)
        if not path.exists():
            raise DocumentNotFound(doc.id)
        return path

    async def stats(self) -> dict:
        return await self.docs.stats()

    async def search(self, req: SearchRequest) -> List[dict]:
        if req.category:
            self._check_category(req.category)
        [vector] = await self.pipeline.embed([req.query])
        hits = await self.vectors.search(
            vector, req.top_k,
            {"status": req.status, "category": req.category, "source_type": req.source_type},
        )
        return [
            {"score": h["score"], "doc_id": h.get("doc_id"), "chunk_id": h.get("chunk_id"),
             "chunk_index": h.get("chunk_index", 0), "title": h.get("title"), "category": h.get("category"),
             "source_type": h.get("source_type"), "status": h.get("status"), "content": h.get("content", "")}
            for h in hits
        ]

    # ------------------------------------------------------------------ change

    async def update_meta(self, doc_id: str, patch: DocumentPatch) -> Document:
        doc = await self.get(doc_id)
        fields = patch.model_dump(exclude_unset=True)
        if "category" in fields:
            if fields["category"] is None:
                raise InvalidInputError("category không được để trống")
            self._check_category(fields["category"])
        if "title" in fields:
            if not (fields["title"] or "").strip():
                raise InvalidInputError("title không được để trống")
            fields["title"] = fields["title"].strip()
        if "tags" in fields:
            fields["tags"] = parse_tags(fields["tags"])
        if "description" in fields:
            fields["description"] = (fields["description"] or "").strip()
        if not fields:
            return doc

        updated = await self.docs.update(doc_id, fields)
        if not updated:
            raise DocumentNotFound(doc_id)
        # Chunks of a document still in processing get the new values when processing writes them.
        sync = {k: fields[k] for k in ("title", "category", "tags") if k in fields}
        if sync and doc.status != "processing":
            await self.vectors.set_payload_by_doc(doc_id, sync)
        return updated

    async def publish(self, doc_id: str) -> Document:
        return await self._set_status(doc_id, frm="draft", to="published")

    async def unpublish(self, doc_id: str) -> Document:
        return await self._set_status(doc_id, frm="published", to="draft")

    async def start_reprocess(self, doc_id: str) -> Document:
        """Move back to 'processing'; the caller schedules process(doc_id)."""
        doc = await self.get(doc_id)
        self.file_path(doc)  # original file must still be there
        updated = await self.docs.update(
            doc_id, {"status": "processing", "error": None},
            only_if_status=["draft", "failed", "published"],
        )
        if not updated:
            raise InvalidStateError("Tài liệu đang được xử lý", status=doc.status)
        # Hide old chunks from the agent while reprocessing.
        await self.vectors.set_payload_by_doc(doc_id, {"status": "processing"})
        return updated

    async def delete(self, doc_id: str) -> None:
        doc = await self.get(doc_id)
        if doc.status == "processing":
            raise InvalidStateError("Tài liệu đang được xử lý, chưa xóa được", status=doc.status)
        await self.vectors.delete_by_doc(doc_id)
        await self.docs.delete(doc_id)
        self._path(doc).unlink(missing_ok=True)
        logger.info(f"Deleted document {doc_id}")

    # ------------------------------------------------------------------ helpers

    async def _set_status(self, doc_id: str, *, frm: str, to: str) -> Document:
        doc = await self.get(doc_id)
        if doc.status != frm:
            raise InvalidStateError(f"Chỉ chuyển được từ '{frm}' sang '{to}'", status=doc.status)
        await self.vectors.set_payload_by_doc(doc_id, {"status": to})
        updated = await self.docs.update(doc_id, {"status": to}, only_if_status=[frm])
        if not updated:  # changed concurrently: put Qdrant back in line with Mongo
            current = await self.get(doc_id)
            await self.vectors.set_payload_by_doc(doc_id, {"status": current.status})
            raise InvalidStateError(f"Chỉ chuyển được từ '{frm}' sang '{to}'", status=current.status)
        return updated

    @staticmethod
    def _check_category(category: str) -> None:
        if category not in CATEGORIES:
            raise InvalidInputError(f"category '{category}' không hợp lệ", allowed=list(CATEGORIES))

    def _path(self, doc: Document) -> Path:
        return self.data_dir / doc.file.path

    @staticmethod
    def _chunk_payload(doc: Document, status: str) -> dict:
        return {"title": doc.title, "category": doc.category, "tags": doc.tags,
                "source_type": doc.source_type, "status": status}


async def _read(stream, n: int) -> bytes:
    """Read from a sync file object or an async one (Starlette UploadFile)."""
    data = stream.read(n)
    if asyncio.iscoroutine(data):
        data = await data
    return data
