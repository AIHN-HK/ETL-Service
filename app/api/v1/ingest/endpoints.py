"""Legacy one-shot ingestion, kept for batch scripts. CMS uses /v1/documents instead.

Creates a document like POST /v1/documents but processes it before answering. The document ends
in 'draft' (publish it from the CMS or POST /v1/documents/{id}/publish).
"""
import json
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.deps import get_document_service
from app.core.config import CATEGORIES
from app.schemas import IngestResult
from app.services.documents import DocumentService

router = APIRouter()


@router.post("/", response_model=IngestResult, summary="Nạp một file và xử lý ngay (cho script)")
async def ingest(
    file: UploadFile = File(...),
    type: Optional[str] = Form(default=None, description="Bỏ qua: loại suy từ đuôi file"),
    metadata: Optional[str] = Form(default="{}", description='JSON, ví dụ {"category": "nghe", "tags": "a,b"}'),
    svc: DocumentService = Depends(get_document_service),
):
    try:
        meta = json.loads(metadata or "{}")
        if not isinstance(meta, dict):
            meta = {}
    except json.JSONDecodeError:
        meta = {}
    category = meta.get("category") if meta.get("category") in CATEGORIES else "khac"

    doc = await svc.create_upload(filename=file.filename or "", stream=file, category=category,
                                  title=meta.get("title"), tags=meta.get("tags"),
                                  description=meta.get("description", ""))
    doc = await svc.process(doc.id)
    ok = doc is not None and doc.status == "draft"
    return IngestResult(
        status="success" if ok else "error",
        chunks_count=doc.chunks_count if ok else 0,
        embeddings_count=doc.chunks_count if ok else 0,
        indexed_docs=1 if ok else 0,
        document_id=doc.id if doc else None,
        errors=[] if ok else [doc.error if doc and doc.error else "processing failed"],
    )
