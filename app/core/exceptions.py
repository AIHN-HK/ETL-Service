"""Custom exceptions for knowledge ingestion service."""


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
    """Raised when database operations (ES/Mongo) fail."""
    pass
