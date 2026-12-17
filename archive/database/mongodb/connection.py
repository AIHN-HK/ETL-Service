from motor.motor_asyncio import AsyncIOMotorClient
from database.config import settings

class MongoDBConnection:
    client: AsyncIOMotorClient = None

db_connection = MongoDBConnection()

async def get_mongo_client() -> AsyncIOMotorClient:
    if db_connection.client is None:
        db_connection.client = AsyncIOMotorClient(settings.MONGODB_URL)
    return db_connection.client

async def get_mongo_db():
    client = await get_mongo_client()
    return client[settings.MONGO_DB]
