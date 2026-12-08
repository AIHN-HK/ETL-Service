"""
Qdrant Setup Script.

Creates collection and payload indexes on Qdrant Cloud.
Equivalent to database/elasticsearch/setup.py
"""
import sys
import os

# Add path to access database modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from database.config import settings
from database.qdrant.connection import get_qdrant_client, close_qdrant_client
from database.qdrant.models.collection_config import (
    COLLECTION_NAME,
    VECTOR_CONFIG,
    PAYLOAD_INDEXES
)


def init_qdrant():
    """Initialize Qdrant collection and indexes."""
    print(" Initializing Qdrant Collection...")
    
    client = get_qdrant_client()
    
    try:
        # Get collection name from settings or use default
        collection_name = getattr(settings, 'QDRANT_COLLECTION', COLLECTION_NAME)
        
        # Check if collection exists
        collections = client.get_collections().collections
        exists = any(c.name == collection_name for c in collections)
        
        if exists:
            info = client.get_collection(collection_name)
            print(f" Collection '{collection_name}' already exists")
            print(f"   Vectors: {info.points_count}")
            print(f"   Dimension: {info.config.params.vectors.size}")
        else:
            # Create collection
            print(f"Creating collection '{collection_name}'...")
            client.create_collection(
                collection_name=collection_name,
                vectors_config=VECTOR_CONFIG
            )
            print(f" Created collection: {collection_name}")
            print(f"   - Vector size: {VECTOR_CONFIG.size}")
            print(f"   - Distance: {VECTOR_CONFIG.distance}")
            
            # Create payload indexes
            print("Creating payload indexes...")
            for field_name, field_type in PAYLOAD_INDEXES:
                client.create_payload_index(
                    collection_name=collection_name,
                    field_name=field_name,
                    field_schema=field_type
                )
                print(f"   - {field_name}: {field_type}")
            
            print(" Qdrant setup complete!")
            
    except Exception as e:
        print(f" Error initializing Qdrant: {e}")
        import traceback
        traceback.print_exc()
    finally:
        close_qdrant_client()


if __name__ == "__main__":
    init_qdrant()
