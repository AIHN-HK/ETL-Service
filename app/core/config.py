"""Application configuration using Pydantic Settings."""
from pathlib import Path
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings


# Fixed knowledge categories (code -> Vietnamese label). The CMS shows the labels;
# AI-Service filters by the codes. Add a category here, no other code change needed.
CATEGORIES: dict[str, str] = {
    "nghe": "Thông tin nghề",
    "nganh_truong": "Ngành, trường, tuyển sinh",
    "ky_nang": "Kỹ năng",
    "faq": "Hỏi đáp (FAQ)",
    "tu_van_mau": "Buổi tư vấn mẫu",
    "khac": "Khác",
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # App
    APP_NAME: str = "AI Knowledge Ingestion Service"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    HOST: str = "0.0.0.0"
    PORT: int = 8001

    # API Config
    API_V1_PREFIX: str = "/v1"
    # Backend -> ETL calls carry X-Internal-Key. Empty = open only in dev.
    INTERNAL_API_KEY: str = Field(default="", alias="INTERNAL_API_KEY")

    # Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    DATA_DIR: Path = BASE_DIR / "data"

    # MongoDB (shared with AI-Service: container chatbot_mongo, db knowledge_ingestion)
    MONGODB_URI: str = Field(default="mongodb://localhost:27017", alias="MONGODB_URI")
    MONGO_DB: str = Field(default="knowledge_ingestion", alias="MONGO_DB")
    MONGO_COLLECTION: str = Field(default="documents", alias="MONGO_COLLECTION")

    # Qdrant (shared with AI-Service: container chatbot_qdrant)
    QDRANT_URL: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    QDRANT_API_KEY: Optional[str] = Field(default=None, alias="QDRANT_API_KEY")
    QDRANT_COLLECTION: str = Field(default="knowledge_vectors", alias="QDRANT_COLLECTION")

    # OpenAI Embedding Config
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_embedding_model: str = Field(default="text-embedding-3-small", alias="OPENAI_EMBEDDING_MODEL")
    EMBEDDING_DIM: int = Field(default=1536, alias="EMBEDDING_DIM")

    # Processing Config
    CHUNK_SIZE: int = Field(default=1000, alias="CHUNK_SIZE")
    CHUNK_OVERLAP: int = Field(default=200, alias="CHUNK_OVERLAP")

    # Per-document resource budgets (also enforced before expensive work).
    MAX_DOCUMENT_CHARS: int = Field(default=500_000, gt=0)
    MAX_DOCUMENT_CHUNKS: int = Field(default=500, gt=0)
    MAX_EMBEDDING_TOKENS: int = Field(default=500_000, gt=0)
    EMBEDDING_TIMEOUT_SECONDS: int = Field(default=180, gt=0)
    MAX_PDF_PAGES: int = Field(default=300, gt=0)
    MAX_DOCX_EXPANDED_MB: int = Field(default=50, gt=0)
    MAX_DOCX_ENTRIES: int = Field(default=2_000, gt=0)
    MAX_MEDIA_DURATION_SECONDS: int = Field(default=1_800, gt=0)
    MEDIA_TIMEOUT_SECONDS: int = Field(default=120, gt=0)

    # Advanced Processing Config
    CONCURRENCY_LIMIT: int = Field(default=5, alias="CONCURRENCY_LIMIT")
    MAX_RETRY: int = Field(default=3, alias="MAX_RETRY")
    RETRY_DELAY: float = Field(default=2.0, alias="RETRY_DELAY")

    # CMS uploads
    MAX_UPLOAD_MB: int = Field(default=200, alias="MAX_UPLOAD_MB")
    PROCESS_CONCURRENCY: int = Field(default=2, alias="PROCESS_CONCURRENCY")

    class Config:
        env_file = ".env"
        extra = "ignore"
        populate_by_name = True

    @property
    def app_name(self) -> str:
        return self.APP_NAME

    @property
    def api_v1_prefix(self) -> str:
        return self.API_V1_PREFIX

    @property
    def is_dev(self) -> bool:
        return self.APP_ENV.lower() in {"dev", "development", "local"}

    @property
    def files_dir(self) -> Path:
        """Where original uploaded files are kept (data/files)."""
        return self.DATA_DIR / "files"


settings = Settings()

# Ensure data directory exists
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
