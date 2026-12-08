# Knowledge Ingestion Service

ETL pipeline xử lý tài liệu (PDF, FAQ, audio) và tạo embeddings cho hệ thống RAG.

## Công nghệ

- **Python 3.11** + FastAPI
- **MongoDB Atlas** (metadata storage)
- **Qdrant Cloud** (vector storage)
- **OpenAI** (text-embedding-3-small)
- **Docker** + **GitHub Actions** CI/CD

## Cấu trúc

```
app/
├── api/v1/ingest/     # Ingestion API endpoints
├── core/              # Config, logging, exceptions
├── database/          # MongoDB + Qdrant repositories
├── schemas/           # Pydantic models
└── services/
    ├── embedding/     # OpenAI embeddings
    ├── ingestion/     # ETL orchestration
    ├── loaders/       # PDF, Audio, Video loaders
    └── processing/    # Clean, chunk, deduplicate
```

## Setup

### Requirements
- Python 3.11+
- Docker (optional)
- OpenAI API key

### Quick Start

```bash
# Clone
git clone <repo-url>
cd knowledge-ingestion-service

# Setup
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -r requirements.txt

# Configure .env
cp .env.example .env
# Edit .env with your credentials
```

### Environment Variables

```env
# MongoDB Atlas
MONGODB_URI=mongodb+srv://user:pass@cluster.mongodb.net/knowledge_ingestion

# Qdrant Cloud
QDRANT_URL=https://your-cluster.qdrant.tech:6333
QDRANT_API_KEY=your_api_key
QDRANT_COLLECTION=knowledge_vectors

# OpenAI
OPENAI_API_KEY=sk-...
```

## Usage

### Docker (Recommended)

```bash
docker-compose up -d --build

# Run ingestion
docker-compose exec etl-pipeline python realdata/ingest_faq.py
docker-compose exec etl-pipeline python realdata/ingest_pdf.py
```

### API Endpoints

- `POST /v1/ingest/` - Upload and ingest file
- `GET /health` - Health check

## Data Flow

```
File → Loader → Clean → Chunk → Embed → Qdrant (vectors) + MongoDB (metadata)
```

## CI/CD

- **database branch**: Deploy database setup scripts
- **etl-pipeline branch**: Deploy ETL application
- **main branch**: Production deployment

See [DEPLOYMENT.md](./DEPLOYMENT.md) for details.

## Related Services

- **Chatbot Service**: Reads from Qdrant for RAG search
