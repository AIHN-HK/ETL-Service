"""MongoDB metadata repository implementation."""
from abc import ABC, abstractmethod
from typing import Optional
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings
from app.schemas.metadata_document import MetadataDocument
from app.core.logging import logger


class MetadataRepository(ABC):
    """Base class for metadata repositories."""
    
    @abstractmethod
    async def save_metadata(self, metadata: MetadataDocument):
        """Save metadata to the repository."""
        pass
    
    @abstractmethod
    async def get_metadata(self, id: str) -> Optional[MetadataDocument]:
        """Get metadata by ID."""
        pass


class MongoMetadataRepository(MetadataRepository):
    """MongoDB implementation of metadata repository using Motor (Async)."""
    
    def __init__(self):
        self.client = AsyncIOMotorClient(settings.MONGODB_URL)
        self.db = self.client[settings.MONGO_DB]
        self.collection = self.db.metadata
        logger.info(f"Initialized MongoDB (Async) repository: {settings.MONGODB_URL}, db: {settings.MONGO_DB}")

    async def save_metadata(self, metadata: MetadataDocument):
        """
        Save metadata document to MongoDB asynchronously.
        
        Args:
            metadata: MetadataDocument instance to save
        """
        # Validate schema
        if not isinstance(metadata, MetadataDocument):
            raise TypeError("metadata must be a MetadataDocument instance")
        
        # Convert to dict and handle datetime
        doc_dict = metadata.model_dump(exclude_none=True)
        
        # Convert datetime to ISO format string if present
        if doc_dict.get("created_at") and isinstance(doc_dict["created_at"], datetime):
            doc_dict["created_at"] = doc_dict["created_at"].isoformat()
        if doc_dict.get("updated_at") and isinstance(doc_dict["updated_at"], datetime):
            doc_dict["updated_at"] = doc_dict["updated_at"].isoformat()
        
        # _id is now correctly aliased via Pydantic Field
        
        await self.collection.insert_one(doc_dict)
        logger.info(f"Saved metadata for doc_id: {metadata.doc_id}")

    async def get_metadata(self, id: str) -> Optional[MetadataDocument]:
        """
        Get metadata by ID from MongoDB asynchronously.
        
        Args:
            id: Document ID (_id or doc_id)
            
        Returns:
            MetadataDocument if found, None otherwise
        """
        doc = await self.collection.find_one({"_id": id})
        if doc is None:
            # Try doc_id field
            doc = await self.collection.find_one({"doc_id": id})
        
        if doc is None:
            return None
        
        # Convert _id to string if ObjectId
        if "_id" in doc and hasattr(doc["_id"], "__str__"):
            doc["_id"] = str(doc["_id"])
        
        return MetadataDocument(**doc)
