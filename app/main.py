from contextlib import asynccontextmanager
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1 import api_router
from app.core.config import settings
from app.core.exceptions import DocumentError
from app.core.logging import logger
from app.services.documents import DocumentService


def build_document_service() -> DocumentService:
    """Real wiring: Mongo + Qdrant shared with AI-Service, OpenAI embeddings."""
    from app.database import MongoDocumentRepository, QdrantVectorRepository
    from app.services.ingestion import IngestionService

    return DocumentService(
        docs=MongoDocumentRepository(),
        vectors=QdrantVectorRepository(),
        pipeline=IngestionService(),
    )


def create_app(service_factory: Optional[Callable[[], DocumentService]] = None) -> FastAPI:
    factory = service_factory or build_document_service

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info(f"Starting {settings.app_name}")
        svc = factory()
        await svc.startup()
        app.state.document_service = svc
        yield
        logger.info(f"Shutting down {settings.app_name}")

    app = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        description="ETL tri thức cho RAG và API cho trang CMS. Mọi route /v1 cần header X-Internal-Key "
                    "(Backend gọi sang, Backend tự kiểm quyền admin).",
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url=f"{settings.api_v1_prefix}/docs",
        lifespan=lifespan,
    )

    @app.exception_handler(DocumentError)
    async def document_error_handler(request: Request, exc: DocumentError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, **exc.extra})

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/")
    async def root():
        return {"message": settings.app_name}

    @app.get("/health")
    async def health(request: Request):
        """Checks Mongo and Qdrant for real. 503 when either is down. No key needed."""
        checks = await request.app.state.document_service.health()
        ok = all(checks.values())
        return JSONResponse(status_code=200 if ok else 503,
                            content={"status": "healthy" if ok else "unhealthy", **checks})

    return app


app = create_app()
