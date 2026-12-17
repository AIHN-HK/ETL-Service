"""Knowledge document managed by the CMS (one Mongo record per uploaded file)."""
from datetime import datetime, timezone
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

DocStatus = Literal["processing", "draft", "published", "failed"]
SourceType = Literal["pdf", "docx", "text", "audio", "video", "faq"]

# File extension -> source type. Anything else is rejected with 415.
EXTENSION_TYPES: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "text",
    ".md": "text",
    ".mp3": "audio",
    ".wav": "audio",
    ".m4a": "audio",
    ".mp4": "video",
    ".json": "faq",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FileInfo(BaseModel):
    name: str  # original file name from the upload
    ext: str
    size: int
    sha256: str
    path: str  # relative to DATA_DIR, e.g. "files/<id>.pdf"; never returned by the API


class Document(BaseModel):
    id: str
    title: str
    description: str = ""
    source_type: SourceType
    category: str
    tags: List[str] = []
    status: DocStatus = "processing"
    error: Optional[str] = None
    file: FileInfo
    chunks_count: int = 0
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    processed_at: Optional[datetime] = None

    def public(self) -> dict:
        """API view: hide the on-disk path."""
        data = self.model_dump(mode="json")
        data["file"].pop("path", None)
        return data


class DocumentPatch(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    description: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = None
    tags: Optional[List[str]] = None


class DocumentPage(BaseModel):
    items: List[dict]
    total: int
    page: int
    size: int


class Chunk(BaseModel):
    chunk_id: str
    chunk_index: int
    content: str


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    category: Optional[str] = None
    source_type: Optional[str] = None
    # "published" by default: what the agent would see. None = all statuses (admin debugging).
    status: Optional[DocStatus] = "published"


class SearchHit(BaseModel):
    score: float
    doc_id: str
    chunk_id: str
    chunk_index: int
    title: Optional[str] = None
    category: Optional[str] = None
    source_type: Optional[str] = None
    status: Optional[str] = None
    content: str


def parse_tags(raw: Optional[str | List[str]]) -> List[str]:
    """'a, b,,a' -> ['a', 'b'] (trimmed, de-duplicated, order kept)."""
    if raw is None:
        return []
    items = raw.split(",") if isinstance(raw, str) else raw
    out: List[str] = []
    for t in items:
        t = t.strip()
        if t and t not in out:
            out.append(t[:50])
    return out[:20]
