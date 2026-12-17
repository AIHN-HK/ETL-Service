# Deployment Guide

## Overview

This service uses **cloud databases** for storage:
- **MongoDB Atlas** - Metadata storage
- **Qdrant Cloud** - Vector storage

CI/CD is handled via GitHub Actions.

## GitHub Secrets

Go to **Settings > Secrets and variables > Actions** and add:

| Secret Name | Description |
|-------------|-------------|
| `VPS_HOST` | Server IP |
| `VPS_USER` | SSH username |
| `VPS_PASSWORD` | SSH password |
| `GIT_USERNAME` | GitHub username |
| `GIT_TOKEN` | GitHub PAT |
| `MONGODB_URI` | MongoDB Atlas connection string |
| `QDRANT_URL` | Qdrant Cloud URL |
| `QDRANT_API_KEY` | Qdrant API key |
| `OPENAI_API_KEY` | OpenAI API key |

---

## Deploy Database Setup (database branch)

```bash
git checkout database
git push origin database
```

GitHub Actions will:
1. SSH to server
2. Run MongoDB Atlas index setup
3. Run Qdrant Cloud collection setup

---

## Deploy ETL Pipeline (etl-pipeline branch)

```bash
git checkout etl-pipeline
git push origin etl-pipeline
```

GitHub Actions will:
1. SSH to server
2. Build Docker image
3. Deploy ETL container
4. Run health check

---

## Manual Deployment

```bash
ssh user@your-server
cd ~/knowledge-ingestion-service
git checkout etl-pipeline
git pull

# Create .env
cat > .env << 'EOF'
MONGODB_URI=mongodb+srv://...
QDRANT_URL=https://...
QDRANT_API_KEY=...
OPENAI_API_KEY=sk-...
EOF

# Deploy
docker-compose up -d --build
```

---

## Verification

```bash
# Health check
curl http://localhost:8002/health

# View logs
docker-compose logs -f etl-pipeline
```

---

## Troubleshooting

### Connection Issues
- Verify MongoDB Atlas IP whitelist includes server IP
- Verify Qdrant Cloud API key is valid
- Check `.env` file has correct values

### Build Errors
```bash
docker-compose build --no-cache etl-pipeline
docker-compose up -d
```

---

## Network Architecture

```
┌────────────────────────────────────┐
│         VPS Server                 │
│  ┌────────────────────────────┐   │
│  │  ETL Pipeline (Port 8002)  │   │
│  └────────────────────────────┘   │
└────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────┐
│         Cloud Services             │
│  ┌──────────────┐ ┌─────────────┐ │
│  │ MongoDB Atlas│ │ Qdrant Cloud│ │
│  └──────────────┘ └─────────────┘ │
└────────────────────────────────────┘
```
