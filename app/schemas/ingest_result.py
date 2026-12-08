from pydantic import BaseModel
from typing import List

class IngestResult(BaseModel):
    status: str
    chunks_count: int
    embeddings_count: int
    indexed_docs: int
    document_id: str | None = None
    errors: List[str] = []