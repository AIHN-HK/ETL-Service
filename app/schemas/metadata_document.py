"""Schema for MongoDB metadata documents."""
from pydantic import BaseModel, Field
from typing import Optional, Dict
from datetime import datetime


class MetadataDocument(BaseModel):
    """Schema for MongoDB metadata document (document-level)."""
    
    # IDs - use Field alias for MongoDB _id compatibility with Pydantic v2
    id: str = Field(alias="_id")  # MongoDB _id field
    doc_id: str  # Duplicate for easier querying
    
    # Source info
    source: str  # Đường dẫn file hoặc blob path
    source_type: str  # "pdf", "audio", "video", etc.
    source_url: Optional[str] = None  # Public URL nếu có
    
    # Document info
    title: Optional[str] = None
    description: Optional[str] = None  # Có thể thêm sau
    
    # Processing stats
    chunks_count: int  # Tổng số chunks được tạo
    embeddings_count: int  # Tổng số embeddings (thường = chunks_count)
    
    # Status
    status: str = "completed"  # "processing", "completed", "failed"
    
    # Custom metadata (flexible)
    metadata: Dict = {}  # Category, language, tags, etc.
    
    # Timestamps
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    class Config:
        populate_by_name = True  # Allow both 'id' and '_id'
        json_schema_extra = {
            "example": {
                "_id": "uuid-doc-123",
                "doc_id": "uuid-doc-123",
                "source": "data/PDF/ENGINEERING_CAREER_HANDBOOK.pdf",
                "source_type": "pdf",
                "title": "Engineering Career Handbook",
                "chunks_count": 45,
                "embeddings_count": 45,
                "status": "completed",
                "metadata": {
                    "category": "engineering",
                    "language": "en"
                },
                "created_at": "2024-01-15T10:30:00Z",
                "updated_at": "2024-01-15T10:30:00Z"
            }
        }
