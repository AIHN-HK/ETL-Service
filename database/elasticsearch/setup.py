import asyncio
import sys
import os

# Create path to access app modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from database.config import settings
from database.elasticsearch.connection import get_es_client
from database.elasticsearch.models.search_index import KNOWLEDGE_INDEX_MAPPING

async def init_elasticsearch():
    print("Initialize Elasticsearch Index...")
    client = await get_es_client()
    try:
        # Check basic connectivity
        info = await client.info()
        print(f"Connected to Elasticsearch: {info.get('version', {}).get('number')}")
        
        index_name = settings.ELASTICSEARCH_INDEX
        print(f"Checking if index '{index_name}' exists...")
        should_create = False
        
        # Check existence (using explicit ignore to avoid legacy errors if any)
        if not await client.indices.exists(index=index_name):
            should_create = True
            
        if should_create:
            print(f"Creating index '{index_name}' with mapping: {KNOWLEDGE_INDEX_MAPPING}")
            # Revert to body param to ensure full structure is passed
            await client.indices.create(
                index=index_name, 
                body=KNOWLEDGE_INDEX_MAPPING
            )
            print(f"TCreated index: {index_name}")
        else:
            print(f"Index {index_name} already exists.")
            
    except Exception as e:
        print(f"Error initializing Elasticsearch: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await client.close()

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(init_elasticsearch())
