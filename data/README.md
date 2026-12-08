# Data Directory

Thư mục chứa dữ liệu đầu vào cho Knowledge Base.

## Cấu trúc

```
data/
├── PDF/          # Tài liệu chuyên sâu (Handbook, Guide...)
├── qa/           # Dữ liệu hỏi đáp (FAQ JSON)
└── Audio/        # File âm thanh (nếu có)
```

## Phân loại Dữ liệu & Cách Ingest

### 1. Dữ liệu PDF (Unstructured)
- **Mục đích:** Cung cấp kiến thức nền tảng, chi tiết cho RAG.
- **Nguồn:** `data/PDF/`
- **Cách xử lý:** Sử dụng API `/v1/ingest/file` của Ingestion Service.
- **Quy trình:** File Upload -> Chunking -> Embedding -> Save Vector.

### 2. Dữ liệu FAQ (Structured)
- **Mục đích:** Trả lời nhanh các câu hỏi thường gặp.
- **Nguồn:** `data/qa/FAQ_30_QUESTIONS.json`
- **Cách xử lý:** Chạy script `ingest_faq.py`.
- **Lệnh thực thi:**
  ```bash
  docker exec -it etl-pipeline python ingest_faq.py
  ```
