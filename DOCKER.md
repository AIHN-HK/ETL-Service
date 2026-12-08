# Docker Setup Guide

## Architecture

This service uses a **separated infrastructure model**:

- **`docker-compose.infra.yml`**: Database infrastructure (MongoDB, Elasticsearch) + UI Tools
- **`docker-compose.yml`**: Application services (ETL Pipeline)

Database setup code lives in the `database` branch. This branch only contains **connection code**.

---

## Quick Start

### Step 1: Start Database Infrastructure

```bash
docker-compose -f docker-compose.infra.yml up -d
```

Wait ~30 seconds for services to be healthy.

### Step 2: Verify Databases (UI)

| Service | URL | Credentials |
|---------|-----|-------------|
| **Mongo Express** | http://localhost:8081 | admin / admin |
| **Kibana** | http://localhost:5601 | - |

### Step 3: Start ETL Service

```bash
docker-compose up -d --build
```

### Step 4: Run Ingestion

```bash
# Enter container
docker-compose exec knowledge-ingestion bash

# Run ingestion
python run_ingestion.py --all
```

Or use the Jupyter Notebook: `demo_ingestion.ipynb`

---

## Services

### knowledge-ingestion

ETL pipeline service for processing documents (PDF, DOCX, Audio, Video).

**Environment Variables** (see `.env.example`):
- `OPENAI_API_KEY`: Required for embedding generation
- `MONGO_*`: MongoDB connection components
- `ELASTICSEARCH_*`: Elasticsearch connection components
- `CHUNK_SIZE`, `CHUNK_OVERLAP`: Text processing parameters

**Volumes**:
- `./data:/app/data`: Input files
- `./model:/app/model`: Sherpa-ONNX model files

### mongodb (Infrastructure)

MongoDB database for storing document metadata.

**Port**: `27018` (host) → `27017` (container)

**Data Persistence**: Named volume `knowledge_mongodb_data`

### elasticsearch (Infrastructure)

Elasticsearch for storing vector embeddings.

**Port**: `9200`

**Data Persistence**: Named volume `knowledge_elasticsearch_data`

---

## Data Persistence

Data is stored in **named Docker volumes**:
- `knowledge_mongodb_data`
- `knowledge_elasticsearch_data`

These volumes persist across container restarts. To backup:

```bash
# MongoDB
docker exec knowledge_mongodb mongodump --out /data/backup

# Elasticsearch
# Use Kibana > Stack Management > Snapshot and Restore
```

---

## Troubleshooting

### Container exits with code 137
- OOM (Out of Memory). Increase Docker memory limit.

### Model files not found
- Ensure `model/` directory contains all required ONNX files.

### Database connection errors
- Check if infrastructure is running: `docker-compose -f docker-compose.infra.yml ps`
- Verify health: `docker-compose -f docker-compose.infra.yml logs`
