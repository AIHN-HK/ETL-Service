"""Shared API dependencies: internal key check and the DocumentService instance."""
import secrets
from typing import Optional

from fastapi import Header, HTTPException, Request

from app.core.config import settings
from app.services.documents import DocumentService


def verify_internal_key(x_internal_key: Optional[str] = Header(default=None)) -> None:
    """Backend -> ETL calls carry X-Internal-Key (the CMS goes through Backend, which checks admin role).
    Without a configured key only dev is open. Same rule as AI-Service (chatbot-service/app/api/deps.py)."""
    expected = settings.INTERNAL_API_KEY
    if not expected:
        if settings.is_dev:
            return
        raise HTTPException(status_code=503, detail="INTERNAL_API_KEY not configured")
    if not x_internal_key or not secrets.compare_digest(x_internal_key, expected):
        raise HTTPException(status_code=401, detail="Invalid internal key")


def get_document_service(request: Request) -> DocumentService:
    return request.app.state.document_service
