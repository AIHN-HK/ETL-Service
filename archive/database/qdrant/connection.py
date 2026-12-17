from qdrant_client import QdrantClient
from database.config import settings


class QdrantConnection:
    client: QdrantClient = None


qdrant_connection = QdrantConnection()


def get_qdrant_client() -> QdrantClient:
    """Get or create Qdrant client singleton."""
    if qdrant_connection.client is None:
        qdrant_connection.client = QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY
        )
    return qdrant_connection.client


def close_qdrant_client():
    """Close Qdrant client."""
    if qdrant_connection.client is not None:
        qdrant_connection.client.close()
        qdrant_connection.client = None
