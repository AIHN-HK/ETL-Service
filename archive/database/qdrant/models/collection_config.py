"""
Qdrant Collection Config - Equivalent to Elasticsearch Index Mapping.

Elasticsearch Schema:
    knowledge_id: keyword     -> Qdrant: payload index (keyword)
    content: text             -> Qdrant: payload field (no full-text search)
    category: keyword         -> Qdrant: payload index (keyword)
    status: keyword           -> Qdrant: payload index (keyword)
    embedding: dense_vector   -> Qdrant: vector (1536, cosine)
"""
from qdrant_client.http.models import Distance, VectorParams, PayloadSchemaType


# Collection configuration
COLLECTION_NAME = "knowledge_vectors"

# Vector configuration (matches OpenAI text-embedding-3-small)
VECTOR_CONFIG = VectorParams(
    size=1536,
    distance=Distance.COSINE
)

# Payload indexes (equivalent to Elasticsearch keyword fields)
PAYLOAD_INDEXES = [
    ("knowledge_id", PayloadSchemaType.KEYWORD),
    ("category", PayloadSchemaType.KEYWORD),
    ("status", PayloadSchemaType.KEYWORD),
]
