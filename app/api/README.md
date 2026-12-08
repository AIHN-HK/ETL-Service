# API Package

Package chứa FastAPI endpoints cho ingestion service.

## Nhiệm vụ

- Định nghĩa REST API endpoints
- Xử lý HTTP requests/responses
- Tích hợp với IngestionService

## Trạng thái

**Đang chờ tích hợp CMS**: Endpoints đã được định nghĩa nhưng service chưa được kích hoạt trong docker-compose. Sẽ được enable khi CMS backend sẵn sàng tích hợp.

## Files

### v1/ingest/endpoints.py
FastAPI endpoints:
- `POST /v1/ingest`: Trigger ingestion cho document
- Nhận IngestRequest, gọi IngestionService, trả về IngestResult

## Sử dụng (Khi được enable)

```bash
POST /v1/ingest
Content-Type: application/json

{
  "source": "data/file.pdf",
  "type": "pdf",
  "title": "Document Title",
  "metadata": {}
}
```

## Lưu ý

- Endpoints hiện tại chỉ được định nghĩa, chưa được expose
- Ingestion hiện tại được thực hiện qua:
  - Script: `run_ingestion.py`
  - Streamlit UI: `streamlit_app.py`
- Khi CMS tích hợp, sẽ uncomment service trong docker-compose.yml
