"""Application configuration using Pydantic Settings."""
from pathlib import Path
from typing import Optional
from pydantic import Field, computed_field
from pydantic_settings import BaseSettings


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
    
    # Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    
    # MongoDB Components
    MONGO_SERVER: str = Field(default="localhost", alias="MONGO_SERVER")
    MONGO_PORT: int = Field(default=27017, alias="MONGO_PORT")
    MONGO_DB: str = Field(default="knowledge_ingestion", alias="MONGO_DB")
    MONGO_INITDB_ROOT_USERNAME: Optional[str] = Field(default=None, alias="MONGO_INITDB_ROOT_USERNAME")
    MONGO_INITDB_ROOT_PASSWORD: Optional[str] = Field(default=None, alias="MONGO_INITDB_ROOT_PASSWORD")
    MONGODB_URI: Optional[str] = Field(default=None, alias="MONGODB_URI")
    
    # Qdrant Vector Database (Cloud)
    QDRANT_URL: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    QDRANT_API_KEY: Optional[str] = Field(default=None, alias="QDRANT_API_KEY")
    QDRANT_COLLECTION: str = Field(default="knowledge_vectors", alias="QDRANT_COLLECTION")
    
    # OpenAI Embedding Config
    openai_api_key: str = Field(alias="OPENAI_API_KEY")
    openai_embedding_model: str = Field(default="text-embedding-3-small", alias="OPENAI_EMBEDDING_MODEL")
    
    # Processing Config
    CHUNK_SIZE: int = Field(default=1000, alias="CHUNK_SIZE")
    CHUNK_OVERLAP: int = Field(default=200, alias="CHUNK_OVERLAP")
    
    # Advanced Processing Config
    CONCURRENCY_LIMIT: int = Field(default=5, alias="CONCURRENCY_LIMIT")
    MAX_RETRY: int = Field(default=3, alias="MAX_RETRY")
    RETRY_DELAY: float = Field(default=2.0, alias="RETRY_DELAY")
    
    # Ingestion Script Config
    INGEST_API_HOST: str = Field(default="localhost", alias="INGEST_API_HOST")
    INGEST_API_PORT: int = Field(default=8002, alias="INGEST_API_PORT")
    INGEST_TIMEOUT: float = Field(default=60.0, alias="INGEST_TIMEOUT")
    PDF_DATA_DIR: Optional[Path] = Field(default=None, alias="PDF_DATA_DIR")
    FAQ_DATA_DIR: Optional[Path] = Field(default=None, alias="FAQ_DATA_DIR")
    
    class Config:
        env_file = ".env"
        extra = "ignore"
        populate_by_name = True

    @computed_field
    @property
    def MONGODB_URL(self) -> str:
        """Construct MongoDB URL from components."""
        if self.MONGODB_URI:
            return self.MONGODB_URI
            
        auth = ""
        if self.MONGO_INITDB_ROOT_USERNAME and self.MONGO_INITDB_ROOT_PASSWORD:
            auth = f"{self.MONGO_INITDB_ROOT_USERNAME}:{self.MONGO_INITDB_ROOT_PASSWORD}@"
        return f"mongodb://{auth}{self.MONGO_SERVER}:{self.MONGO_PORT}"
    

    @property
    def app_name(self) -> str:
        return self.APP_NAME

    @property
    def api_v1_prefix(self) -> str:
        return self.API_V1_PREFIX

    @computed_field
    @property
    def INGEST_API_URL(self) -> str:
        """Construct Ingestion API URL from components."""
        return f"http://{self.INGEST_API_HOST}:{self.INGEST_API_PORT}/v1/ingest/"
    
    @property
    def pdf_data_path(self) -> Path:
        """Get PDF data directory path."""
        if self.PDF_DATA_DIR:
            return Path(self.PDF_DATA_DIR)
        return self.DATA_DIR / "PDF"

    @property
    def faq_data_path(self) -> Path:
        """Get FAQ data directory path."""
        if self.FAQ_DATA_DIR:
            return Path(self.FAQ_DATA_DIR)
        return self.DATA_DIR / "qa"


settings = Settings()

# Ensure data directory exists
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)