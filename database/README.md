# Knowledge Service Database Package

This package handles database interactions for the Knowledge Ingestion Service.

## Structure

- **`config.py`**: Configuration module. Reads environment variables directly.
- **`mongodb/`**: MongoDB specific code.
    - **`models/`**: Pydantic models (`KnowledgeItem`).
    - **`connection.py`**: Manages Motor client.
    - **`setup.py`**: Script to create indexes.
- **`elasticsearch/`**: Elasticsearch specific code.
    - **`models/`**: Index mappings (`search_index.py`).
    - **`connection.py`**: Manages Elasticsearch client.
    - **`setup.py`**: Script to create index.

## Configuration

Requires `.env` file in the project root:

```env
# MongoDB
MONGO_INITDB_ROOT_USERNAME=root
MONGO_INITDB_ROOT_PASSWORD=rootpassword
MONGO_SERVER=localhost
MONGO_PORT=27018
MONGO_DB=knowledge_ingestion

# Elasticsearch
ELASTICSEARCH_HOST=localhost
ELASTICSEARCH_PORT=9200
ELASTICSEARCH_INDEX=knowledge_search_index
```

## Setup Instructions

### 1. Start Databases
```bash
docker-compose up -d
```

### 2. Initialize Schemas
Run these commands from the **root directory** of `knowledge-ingestion-service`:

**MongoDB Init:**
```bash
python database/mongodb/setup.py
```

**Elasticsearch Init:**
```bash
python database/elasticsearch/setup.py
```
