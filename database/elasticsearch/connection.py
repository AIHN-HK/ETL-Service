from elasticsearch import AsyncElasticsearch
from database.config import settings

class ElasticsearchConnection:
    client: AsyncElasticsearch = None

es_connection = ElasticsearchConnection()

async def get_es_client() -> AsyncElasticsearch:
    if es_connection.client is None:
        es_connection.client = AsyncElasticsearch(
            hosts=[settings.ELASTICSEARCH_URL]
        )
    return es_connection.client
