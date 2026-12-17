import asyncio
import sys
import os

# Create path to access app modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from database.config import settings
from database.mongodb.connection import get_mongo_client

async def init_mongodb():
    print("Initialize MongoDB Indexes...")
    try:
        client = await get_mongo_client()
        db = client[settings.MONGO_DB]
        
        # Knowledge Item - Index on keywords and category for basic filtering
        await db.knowledge_items.create_index("keywords")
        await db.knowledge_items.create_index("category")
        await db.knowledge_items.create_index("status")
        print("Created indexes for knowledge_items")

        print("MongoDB Indexes Created Successfully.")
    except Exception as e:
        print(f"Error initializing MongoDB: {e}")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(init_mongodb())
