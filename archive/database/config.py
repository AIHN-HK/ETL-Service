from pydantic_settings import BaseSettings
from typing import Optional
import os

class DatabaseSettings(BaseSettings):
    # MongoDB
    MONGO_INITDB_ROOT_USERNAME: str = "root"
    MONGO_INITDB_ROOT_PASSWORD: str = "rootpassword"
    MONGO_SERVER: str = "localhost"
    MONGO_PORT: int = 27018
    MONGO_DB: str = "knowledge_ingestion"
    
    # Cloud Config (Optional)
    MONGODB_URI: Optional[str] = None
    
    # Elasticsearch
    ELASTICSEARCH_HOST: str = "localhost"
    ELASTICSEARCH_PORT: int = 9200
    ELASTICSEARCH_INDEX: str = "knowledge_search_index"
    
    # Qdrant (Cloud)
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION: str = "knowledge_vectors"
    
    @property
    def MONGODB_URL(self) -> str:
        if self.MONGODB_URI:
            return self.MONGODB_URI
        return f"mongodb://{self.MONGO_INITDB_ROOT_USERNAME}:{self.MONGO_INITDB_ROOT_PASSWORD}@{self.MONGO_SERVER}:{self.MONGO_PORT}"

    @property
    def ELASTICSEARCH_URL(self) -> str:
        return f"http://{self.ELASTICSEARCH_HOST}:{self.ELASTICSEARCH_PORT}"

    class Config:
        case_sensitive = True
        env_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
        env_file_encoding = 'utf-8'
        extra = "ignore"

settings = DatabaseSettings()
