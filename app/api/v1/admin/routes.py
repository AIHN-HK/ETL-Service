"""CMS helpers: category list and counters."""
from fastapi import APIRouter, Depends

from app.api.deps import get_document_service
from app.core.config import CATEGORIES
from app.services.documents import DocumentService

router = APIRouter()


@router.get("/categories", summary="Các nhóm tài liệu")
async def categories():
    return [{"code": code, "label": label} for code, label in CATEGORIES.items()]


@router.get("/stats", summary="Thống kê theo trạng thái, nhóm, loại")
async def stats(svc: DocumentService = Depends(get_document_service)):
    return await svc.stats()
