"""
Local Setup Script for Cloud Databases.

Initializes indexes and collections on:
- MongoDB Atlas (metadata storage)
- Qdrant Cloud (vector storage)

Usage:
    python scripts/setup_cloud_databases.py

Environment Variables Required:
    MONGODB_URI - MongoDB Atlas connection string
    QDRANT_URL - Qdrant Cloud URL
    QDRANT_API_KEY - Qdrant Cloud API key
"""
import asyncio
import os
import sys
from pathlib import Path

# Add project root to path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
load_dotenv()

# ============================================
# MongoDB Atlas Setup
# ============================================
async def setup_mongodb():
    """Create MongoDB collections and indexes."""
    from motor.motor_asyncio import AsyncIOMotorClient
    
    mongodb_uri = os.getenv("MONGODB_URI")
    if not mongodb_uri:
        print("❌ MONGODB_URI not set!")
        return False
    
    print(f"📦 Connecting to MongoDB Atlas...")
    
    try:
        client = AsyncIOMotorClient(mongodb_uri)
        db = client.knowledge_ingestion
        
        # Test connection
        await client.admin.command('ping')
        print("✅ Connected to MongoDB Atlas")
        
        # Create documents collection
        collection = db.documents
        
        # Create indexes
        await collection.create_index("doc_id", unique=True)
        await collection.create_index("source_type")
        await collection.create_index("created_at")
        await collection.create_index("status")
        
        print("✅ Created MongoDB indexes:")
        print("   - doc_id (unique)")
        print("   - source_type")
        print("   - created_at")
        print("   - status")
        
        # Get current count
        count = await collection.count_documents({})
        print(f"📊 Current documents: {count}")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ MongoDB setup failed: {e}")
        return False


# ============================================
# Qdrant Cloud Setup
# ============================================
def setup_qdrant():
    """Create Qdrant collection with vector config."""
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import Distance, VectorParams
    
    qdrant_url = os.getenv("QDRANT_URL")
    qdrant_api_key = os.getenv("QDRANT_API_KEY")
    collection_name = os.getenv("QDRANT_COLLECTION", "knowledge_vectors")
    
    if not qdrant_url or not qdrant_api_key:
        print("❌ QDRANT_URL or QDRANT_API_KEY not set!")
        return False
    
    print(f"\n🔷 Connecting to Qdrant Cloud...")
    
    try:
        client = QdrantClient(url=qdrant_url, api_key=qdrant_api_key)
        
        # Check if collection exists
        collections = client.get_collections().collections
        exists = any(c.name == collection_name for c in collections)
        
        if exists:
            info = client.get_collection(collection_name)
            print(f"✅ Collection '{collection_name}' already exists")
            print(f"📊 Current vectors: {info.points_count}")
        else:
            # Create collection with text-embedding-3-small dimensions (1536)
            client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(
                    size=1536,  # OpenAI text-embedding-3-small
                    distance=Distance.COSINE
                )
            )
            print(f"✅ Created Qdrant collection: {collection_name}")
            print("   - Vector size: 1536 (text-embedding-3-small)")
            print("   - Distance: COSINE")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ Qdrant setup failed: {e}")
        return False


# ============================================
# Main
# ============================================
async def main():
    print("=" * 50)
    print("🚀 Cloud Database Setup Script")
    print("=" * 50)
    
    # Show current config
    print(f"\n📋 Configuration:")
    print(f"   MONGODB_URI: {'✓ Set' if os.getenv('MONGODB_URI') else '✗ Missing'}")
    print(f"   QDRANT_URL: {'✓ Set' if os.getenv('QDRANT_URL') else '✗ Missing'}")
    print(f"   QDRANT_API_KEY: {'✓ Set' if os.getenv('QDRANT_API_KEY') else '✗ Missing'}")
    print()
    
    # Setup MongoDB
    mongo_ok = await setup_mongodb()
    
    # Setup Qdrant
    qdrant_ok = setup_qdrant()
    
    # Summary
    print("\n" + "=" * 50)
    print("📝 Summary:")
    print(f"   MongoDB Atlas: {'✅ OK' if mongo_ok else '❌ Failed'}")
    print(f"   Qdrant Cloud:  {'✅ OK' if qdrant_ok else '❌ Failed'}")
    print("=" * 50)
    
    if mongo_ok and qdrant_ok:
        print("\n🎉 All cloud databases are ready!")
        return 0
    else:
        print("\n⚠️  Some databases failed to setup. Check errors above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
