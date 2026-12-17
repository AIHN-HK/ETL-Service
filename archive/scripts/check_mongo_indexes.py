"""
Script to check existing MongoDB indexes on Cloud Atlas.
Usage: python scripts/check_mongo_indexes.py
"""
import asyncio
import os
import sys
from pprint import pprint

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from dotenv import load_dotenv
load_dotenv()

from database.config import settings
from motor.motor_asyncio import AsyncIOMotorClient

async def check_indexes():
    print(" Checking MongoDB Indexes...")
    print(f"URL: {settings.MONGODB_URL}")
    print(f"DB: {settings.MONGO_DB}")
    
    try:
        client = AsyncIOMotorClient(settings.MONGODB_URL)
        db = client[settings.MONGO_DB]
        
        # List all collections
        collections = await db.list_collection_names()
        print(f"\n Collections found: {collections}")
        
        for col_name in collections:
            print(f"\n Indexes for collection: '{col_name}'")
            async for index in db[col_name].list_indexes():
                pprint(index)
                
        client.close()
        print("\n Check completed.")
        
    except Exception as e:
        print(f"\n Error connecting to MongoDB: {e}")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(check_indexes())
