from fastapi import APIRouter, Depends

from app.api.deps import verify_internal_key
from app.api.v1.admin import router as admin_router
from app.api.v1.documents import router as documents_router
from app.api.v1.ingest import router as ingest_router
from app.api.v1.search import router as search_router

# Every /v1 route requires X-Internal-Key (Backend is the only caller).
api_router = APIRouter(dependencies=[Depends(verify_internal_key)])
api_router.include_router(documents_router, prefix="/documents", tags=["documents"])
api_router.include_router(search_router, prefix="/search", tags=["search"])
api_router.include_router(admin_router, tags=["cms"])
api_router.include_router(ingest_router, prefix="/ingest", tags=["ingestion (legacy)"])
