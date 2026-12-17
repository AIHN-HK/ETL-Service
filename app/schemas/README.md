# Schemas Package

Pydantic models.

## document.py
- `Document`: bản ghi tài liệu trong Mongo.
  - Thông tin: `id`, `title`, `description`, `source_type`, `category`, `tags`.
  - Trạng thái và kết quả: `status`, `error`, `chunks_count`.
  - `file`: `name`, `ext`, `size`, `sha256`, `path`.
  - Thời điểm: `created_at`, `updated_at`, `processed_at`.
  - `public()` bỏ `file.path` khi trả qua API.
- `status`: `processing` | `draft` | `published` | `failed`.
- `EXTENSION_TYPES`: đuôi file → `source_type` (`pdf`, `docx`, `audio`, `video`, `faq`).
- `DocumentPatch`, `DocumentPage`, `Chunk`, `SearchRequest`, `SearchHit`.
- `parse_tags`: chuẩn hóa tags (cắt khoảng trắng, bỏ trùng).

## ingest_result.py
- `IngestResult`: kết quả của `POST /v1/ingest/` (legacy).
