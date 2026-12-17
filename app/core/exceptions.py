"""Custom exceptions for knowledge ingestion service."""
from typing import Optional


class IngestionError(Exception):
    """Base exception for all ingestion-related errors."""
    pass


class LoaderError(IngestionError):
    """Raised when file loading fails."""
    pass


class ProcessingError(IngestionError):
    """Raised when text processing (cleaning, chunking) fails."""
    pass


class EmbeddingError(IngestionError):
    """Raised when embedding generation fails."""
    pass


class RepositoryError(IngestionError):
    """Raised when database operations (Mongo/Qdrant) fail."""
    pass


# --- CMS document errors (mapped to HTTP codes in app/main.py) ---

class DocumentError(Exception):
    status_code = 400

    def __init__(self, message: str, **extra):
        super().__init__(message)
        self.message = message
        self.extra = extra


class DocumentNotFound(DocumentError):
    status_code = 404

    def __init__(self, doc_id: str):
        super().__init__(f"Không tìm thấy tài liệu {doc_id}", doc_id=doc_id)


class DuplicateDocumentError(DocumentError):
    status_code = 409

    def __init__(self, existing_id: Optional[str]):
        super().__init__("File này đã được tải lên", existing_id=existing_id)


class InvalidStateError(DocumentError):
    status_code = 409


class FileTooLargeError(DocumentError):
    status_code = 413


class UnsupportedFileError(DocumentError):
    status_code = 415


class InvalidInputError(DocumentError):
    status_code = 422
