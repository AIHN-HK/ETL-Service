"""Schema for Elasticsearch vector documents."""
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime


class VectorDocument(BaseModel):
    """Schema for Elasticsearch vector document (chunk-level)."""
    
    # IDs
    chunk_id: str  
    doc_id: str    
    
    # Content
    content: str   
    embedding: List[float]  
    
    # Metadata for filtering/searching
    source_type: str 
    chunk_index: int  # Thứ tự chunk trong document (0, 1, 2...)
    
    # Optional metadata
    title: Optional[str] = None  
    source: Optional[str] = None
    
    # Timestamps
    created_at: Optional[datetime] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "chunk_id": "uuid-chunk-1",
                "doc_id": "uuid-doc-123",
                "content": "Engineering is a broad field...",
                "embedding": [0.1, 0.2, 0.3],
                "source_type": "pdf",
                "chunk_index": 0,
                "title": "Engineering Career Handbook",
                "source": "data/PDF/ENGINEERING_CAREER_HANDBOOK.pdf",
                "created_at": "2024-01-15T10:30:00Z"
            }
        }
