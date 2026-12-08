# Schemas Package

Package định nghĩa Pydantic models cho validation và serialization.

## Nhiệm vụ

- Định nghĩa cấu trúc dữ liệu cho API requests/responses
- Định nghĩa cấu trúc dữ liệu cho database documents
- Validation và type checking

## Files

### ingest_request.py
Schema cho ingestion request:
- `source`: Đường dẫn file
- `type`: Loại document (pdf, audio)
- `title`: Tiêu đề (optional)
- `source_url`: URL (optional)
- `metadata`: Dictionary metadata tùy chỉnh

### ingest_result.py
Schema cho ingestion result:
- `status`: Trạng thái (success, error)
- `chunks_count`: Số chunks đã tạo
- `embeddings_count`: Số embeddings đã tạo
- `indexed_docs`: Số documents đã index
- `errors`: Danh sách lỗi (nếu có)

### vector_document.py
Schema cho Elasticsearch document (chunk-level):
- `chunk_id`: ID duy nhất của chunk
- `doc_id`: ID document cha
- `content`: Nội dung văn bản
- `embedding`: Vector embedding
- `source_type`: Loại document
- `chunk_index`: Vị trí chunk
- `title`, `source`: Metadata

### metadata_document.py
Schema cho MongoDB document (document-level):
- `_id`: Document ID
- `doc_id`: ID document
- `source`: Đường dẫn file
- `source_type`: Loại document
- `chunks_count`: Số chunks
- `embeddings_count`: Số embeddings
- `status`: Trạng thái xử lý
- `metadata`: Dictionary metadata

## Sử dụng

```python
from app.schemas import IngestRequest, IngestResult, VectorDocument, MetadataDocument

request = IngestRequest(
    source="data/file.pdf",
    type="pdf",
    title="Document Title"
)

vector_doc = VectorDocument(
    chunk_id="uuid",
    doc_id="doc-uuid",
    content="text content",
    embedding=[0.1, 0.2, ...],
    source_type="pdf",
    chunk_index=0
)
```
