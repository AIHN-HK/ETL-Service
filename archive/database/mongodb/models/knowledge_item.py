from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

class KnowledgeStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"

class KnowledgeCategory(str, Enum):
    CAREER = "career"
    EDUCATION = "education"
    SKILLS = "skills"
    OTHER = "other"

class KnowledgeItem(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    title: str
    category: KnowledgeCategory
    raw_content: str
    status: KnowledgeStatus
    keywords: List[str] = []
    metadata: Dict[str, Any] = {}
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
