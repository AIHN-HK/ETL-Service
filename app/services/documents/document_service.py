"""CMS document lifecycle on top of the ETL pipeline.

States: processing -> draft | failed ; draft <-> published ; draft/failed/published -reprocess-> processing.
Mongo `documents` holds the record, Qdrant holds one point per chunk with the same status,
data/files/ holds the original upload so a document can be downloaded or reprocessed.
"""
import asyncio
import hashlib
import os
import uuid
from datetime import timedelta
from itertools import islice
from pathlib import Path
from typing import BinaryIO, List, Optional

from pymongo.errors import ConnectionFailure, ExecutionTimeout, WriteConcernError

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
from app.services.embedding.embedder import validate_embedding_budget

STALE_REASON = "Bị ngắt khi service khởi động lại, hãy xử lý lại"
_READ_BLOCK = 1024 * 1024
_ORPHAN_SCAN_MAX = 10_000
JOB_TIMEOUT_SECONDS = 15 * 60
STALE_AFTER = timedelta(minutes=30)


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
        # ponytail: single replica; cross-process coordination requires a durable job lease.
        self._transitions = asyncio.Lock()
        self._active_jobs: set[str] = set()

    # ------------------------------------------------------------------ lifecycle

    async def startup(self) -> None:
        """Create indexes and fail jobs that were cut by a restart. Errors are logged, not raised,
        so the service still starts and /health reports what is down."""
        try:
            await self.docs.ensure_indexes()
            n = await self.docs.fail_stale_processing(STALE_REASON, before=utcnow() - STALE_AFTER)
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
        self._check_files_dir()
        self.files_dir.mkdir(parents=True, exist_ok=True)
        part = self.files_dir / f"{doc_id}{ext}.part"
        sha, size = hashlib.sha256(), 0
        part_created = False
        try:
            with part.open("xb") as out:
                part_created = True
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
            # Atomic hard link fails instead of overwriting a file of another upload.
            final.hardlink_to(part)
            try:
                await self.docs.insert(doc)
            except DuplicateDocumentError:
                final.unlink(missing_ok=True)
                raise
            except (asyncio.CancelledError, TimeoutError, ConnectionFailure, ExecutionTimeout, WriteConcernError):
                # The insert might still commit. Preserve the original for reconciliation.
                logger.warning(f"Upload insert outcome unknown; retained file for doc_id={doc_id}")
                raise
            except Exception:
                try:
                    missing = await self.docs.get(doc_id) is None
                except (Exception, asyncio.CancelledError):
                    missing = False
                if missing:
                    final.unlink(missing_ok=True)
                else:
                    logger.warning(f"Upload insert outcome unknown; retained file for doc_id={doc_id}")
                raise
            logger.info(f"Uploaded {doc.file.name} as {doc_id} ({source_type}, {size} bytes)")
            return doc
        finally:
            if part_created:
                part.unlink(missing_ok=True)

    async def find_orphan_files(self, limit: int = 100) -> list[str]:
        """Dry-run: inspect up to 10,000 entries. Results are candidates, not safe-to-delete proof."""
        if limit <= 0:
            return []
        self._check_files_dir()
        try:
            fd = os.open(self.files_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return []
        orphans: list[str] = []
        try:
            with os.scandir(fd) as entries:
                for entry in islice(entries, _ORPHAN_SCAN_MAX):
                    doc_id, _, ext = entry.name.rpartition(".")
                    if f".{ext}" not in EXTENSION_TYPES or not entry.is_file(follow_symlinks=False):
                        continue
                    try:
                        if str(uuid.UUID(doc_id)) != doc_id:
                            continue
                    except ValueError:
                        continue
                    try:
                        os.stat(f"{entry.name}.part", dir_fd=fd, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        continue  # the upload may be between creating final and inserting metadata
                    if await self.docs.get(doc_id) is None:
                        orphans.append(entry.name)
                        if len(orphans) == limit:
                            break
        finally:
            os.close(fd)
        return orphans

    async def process(self, doc_id: str) -> Optional[Document]:
        """Run the pipeline for a document in 'processing'. Never raises: failures end in 'failed'."""
        if doc_id in self._active_jobs:
            return await self.docs.get(doc_id)
        self._active_jobs.add(doc_id)
        try:
            return await asyncio.wait_for(self._run_job(doc_id), timeout=JOB_TIMEOUT_SECONDS)
        except Exception as e:
            logger.exception(f"Processing {doc_id} failed: {e}")
            async with self._transitions:
                current = await self.docs.get(doc_id)
                if not current or current.status != "processing":
                    return current  # Mongo commit may have succeeded before a transport error
                try:
                    await self.vectors.delete_by_doc(doc_id)
                except Exception:
                    logger.exception(f"Chunk cleanup failed for {doc_id}")
                return await self.docs.update(
                    doc_id, {"status": "failed", "error": str(e)[:1000] or type(e).__name__,
                             "chunks_count": 0, "processed_at": utcnow()},
                    only_if_status=["processing"],
                )
        finally:
            self._active_jobs.discard(doc_id)

    async def _run_job(self, doc_id: str) -> Optional[Document]:
        async with self._sem:
            async with self._transitions:
                doc = await self.docs.get(doc_id)
            if doc and doc.status == "processing":
                return await self._process(doc)
            return doc

    async def _process(self, doc: Document) -> Document:
        doc_id = doc.id
        path = self.file_path(doc)
        if path.stat().st_size > self.max_bytes:
            raise FileTooLargeError("File exceeds upload size limit")
        chunks = await self.pipeline.build_chunks(doc.source_type, path)
        validate_embedding_budget(chunks)
        vectors = await self.pipeline.embed(chunks)
        async with self._transitions:
            await self.vectors.delete_by_doc(doc_id)
            await self.vectors.upsert_chunks(
                doc_id, [str(uuid.uuid4()) for _ in chunks], chunks, vectors,
                payload=self._chunk_payload(doc, status="draft"),
            )
            done = await self.docs.update(
                doc_id, {"status": "draft", "error": None, "chunks_count": len(chunks), "processed_at": utcnow()},
                only_if_status=["processing"],
            )
            if not done:
                raise InvalidStateError("Processing state changed", status=doc.status)
            logger.info(f"Processed {doc_id}: {len(chunks)} chunks")
            return done

    # ------------------------------------------------------------------ read

    async def get(self, doc_id: str) -> Document:
        doc = await self.docs.get(doc_id)
        if not doc:
            raise DocumentNotFound(doc_id)
        return doc

    async def list(self, **filters):
        return await self.docs.list(**filters)

    async def chunks(self, doc_id: str, offset: int = 0, limit: int = 50) -> dict:
        doc = await self.get(doc_id)
        page = await self.vectors.list_chunks(doc_id, offset=offset, limit=limit)
        items = [
            {"chunk_id": c.get("chunk_id"), "chunk_index": c.get("chunk_index", 0), "content": c.get("content", "")}
            for c in page
        ]
        return {"items": items, "total": doc.chunks_count, "offset": offset, "limit": limit}

    def file_path(self, doc: Document) -> Path:
        path = self._path(doc)
        if not path.is_file():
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
        async with self._transitions:
            doc = await self.get(doc_id)
            self.file_path(doc)
            if doc.status == "processing":
                raise InvalidStateError("Tài liệu đang được xử lý", status=doc.status)
            return await self._transition(doc, "processing", error=None)

    async def delete(self, doc_id: str) -> None:
        async with self._transitions:
            doc = await self.get(doc_id)
            if doc.status == "processing":
                raise InvalidStateError("Tài liệu đang được xử lý, chưa xóa được", status=doc.status)
            path = self._path(doc)
            await self._transition(doc, "processing")  # claim via CAS before irreversible deletion
            try:
                await self.vectors.delete_by_doc(doc_id)
                if not await self.docs.delete(doc_id, only_if_status="processing"):
                    raise InvalidStateError("Document changed during deletion", status="processing")
            except (Exception, asyncio.CancelledError):
                # Chunks may be partially deleted. Keep original file for reprocess; never republish.
                try:
                    current = await self.docs.get(doc_id)
                    if current is None:  # ambiguous delete committed
                        path.unlink(missing_ok=True)
                    else:
                        await self.docs.update(doc_id, {"status": "failed", "chunks_count": 0,
                                                       "error": "Deletion interrupted; retry or reprocess"},
                                               only_if_status=["processing"])
                        await self.vectors.set_payload_by_doc(doc_id, {"status": "failed"})
                except Exception:
                    logger.exception(f"Deletion compensation failed for {doc_id}")
                raise
            try:
                path.unlink(missing_ok=True)
            except OSError:
                # Logical deletion committed; do not pretend a document still exists.
                logger.exception(f"Orphan original file requires cleanup for {doc_id}")
                raise
            logger.info(f"Deleted document {doc_id}")

    # ------------------------------------------------------------------ helpers

    async def _set_status(self, doc_id: str, *, frm: str, to: str) -> Document:
        async with self._transitions:
            doc = await self.get(doc_id)
            if doc.status != frm:
                raise InvalidStateError(f"Chỉ chuyển được từ '{frm}' sang '{to}'", status=doc.status)
            return await self._transition(doc, to)

    async def _transition(self, doc: Document, to: str, **fields) -> Document:
        """Hide before leaving published; publish only after Mongo confirms its CAS."""
        doc_id = doc.id
        try:
            if to != "published":
                await self.vectors.set_payload_by_doc(doc_id, {"status": to})
            updated = await self.docs.update(doc_id, {"status": to, **fields}, only_if_status=[doc.status])
            if not updated:
                raise InvalidStateError("Document changed concurrently", status=doc.status)
            if to == "published":
                await self.vectors.set_payload_by_doc(doc_id, {"status": to})
            return updated
        except (Exception, asyncio.CancelledError):
            try:
                # On failure to publish, hide possibly partially published points BEFORE rollback.
                current = await self.docs.get(doc_id)
                if current and current.status == to:
                    if to == "published":
                        await self.vectors.set_payload_by_doc(doc_id, {"status": doc.status})
                    restore = {k: getattr(doc, k) for k in fields}
                    await self.docs.update(doc_id, {"status": doc.status, **restore}, only_if_status=[to])
                    current = await self.docs.get(doc_id)
                if current:
                    # Mongo confirmation is required even if the failed write actually committed.
                    await self.vectors.set_payload_by_doc(doc_id, {"status": current.status})
                else:
                    await self.vectors.set_payload_by_doc(doc_id, {"status": "failed"})
            except Exception:
                logger.exception(f"Transition compensation failed for {doc_id}")
            raise

    @staticmethod
    def _check_category(category: str) -> None:
        if category not in CATEGORIES:
            raise InvalidInputError(f"category '{category}' không hợp lệ", allowed=list(CATEGORIES))

    def _check_files_dir(self) -> None:
        if any(p.is_symlink() for p in [self.files_dir, *self.files_dir.parents]):
            raise InvalidInputError("Unsafe storage path")

    def _path(self, doc: Document) -> Path:
        self._check_files_dir()
        try:
            if str(uuid.UUID(doc.id)) != doc.id or doc.file.ext not in EXTENSION_TYPES:
                raise ValueError
        except ValueError as exc:
            raise InvalidInputError("Unsafe document id or extension") from exc
        expected = Path("files") / f"{doc.id}{doc.file.ext}"
        path = self.data_dir / expected
        if doc.file.path != expected.as_posix() or path.is_symlink() or path.resolve().parent != self.files_dir.resolve():
            raise InvalidInputError("Unsafe document path")
        return path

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
