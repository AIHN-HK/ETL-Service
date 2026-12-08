# Database Package

Package quản lý kết nối và thao tác với databases (Elasticsearch và MongoDB).

## Nhiệm vụ

- Kết nối và quản lý Elasticsearch (lưu vectors)
- Kết nối và quản lý MongoDB (lưu metadata)
- Implement repository pattern cho abstraction

## Files

### elasticsearch.py
Repository cho Elasticsearch:
- `VectorRepository`: Abstract base class
- `ElasticsearchVectorRepository`: Implementation
- Tự động tạo index với mapping cho dense vectors
- Hỗ trợ bulk indexing và vector search (kNN)

### mongodb.py
Repository cho MongoDB:
- `MetadataRepository`: Abstract base class
- `MongoMetadataRepository`: Implementation
- Lưu và truy vấn metadata documents
- Xử lý connection errors

## Sử dụng

```python
from app.database import ElasticsearchVectorRepository, MongoMetadataRepository

vector_repo = ElasticsearchVectorRepository()
await vector_repo.save_vectors(vectors, chunk_ids, texts, ...)

metadata_repo = MongoMetadataRepository()
await metadata_repo.save_metadata(metadata_doc)
```

## Lưu ý

- Elasticsearch index được tạo tự động với mapping cho dense vectors
- MongoDB collection `metadata` được tạo tự động khi insert đầu tiên
- Cả hai repositories đều async và xử lý errors gracefully
