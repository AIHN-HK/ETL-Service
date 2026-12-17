# Database Package

Repository cho MongoDB và Qdrant. Cả hai là hạ tầng của AI-Service (`chatbot_mongo`, `chatbot_qdrant`): ETL ghi, AI-Service đọc.

## Files

### mongodb.py
- `DocumentRepository` (abstract) và `MongoDocumentRepository`.
- Vị trí: db `knowledge_ingestion`, collection `documents`, một bản ghi cho mỗi file tải lên.
- Thao tác:
  - `insert`: trùng `file.sha256` thì báo `DuplicateDocumentError`;
  - `get`, `list` (lọc, tìm tên, phân trang), `delete`;
  - `update(..., only_if_status=[...])`: đổi trạng thái nguyên tử;
  - `fail_stale_processing`, `stats` (`$facet`), `ping`.
- Index: `file.sha256` (unique), `status`, `category`, `created_at`. Tạo lúc khởi động.

### qdrant.py
- `VectorRepository` (abstract) và `QdrantVectorRepository` (`AsyncQdrantClient`).
- Vị trí: collection `knowledge_vectors`, 1536 chiều, cosine. Mỗi điểm là một đoạn.
- Thao tác:
  - `upsert_chunks`, `delete_by_doc`;
  - `set_payload_by_doc`: đăng/gỡ, sửa tên/nhóm/tags mà không embed lại;
  - `list_chunks`, `search` (`query_points` + filter), `ping`.
- Payload index (keyword): `doc_id`, `status`, `category`, `tags`, `source_type`. Tạo lúc khởi động.

Test dùng bản giả trong RAM của hai interface này (`tests/unit/conftest.py`).
