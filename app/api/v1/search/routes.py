"""Retrieval test for admins: what chunks would the agent get for a question."""
from typing import List

from fastapi import APIRouter, Depends

from app.api.deps import get_document_service
from app.schemas.document import SearchHit, SearchRequest
from app.services.documents import DocumentService

router = APIRouter()


@router.post("", response_model=List[SearchHit], summary="Thử tra cứu (mặc định chỉ tài liệu đã đăng)")
async def search(req: SearchRequest, svc: DocumentService = Depends(get_document_service)):
    return await svc.search(req)
