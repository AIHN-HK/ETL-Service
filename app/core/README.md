# Core Package

Package cốt lõi chứa cấu hình, logging và exceptions cho toàn bộ ứng dụng.

## Nhiệm vụ

- Quản lý cấu hình ứng dụng từ environment variables
- Thiết lập logging thống nhất
- Định nghĩa custom exceptions

## Files

### config.py
Quản lý cấu hình ứng dụng sử dụng Pydantic Settings:
- Cấu hình MongoDB, Qdrant (dùng chung với AI-Service), `INTERNAL_API_KEY`
- `CATEGORIES`: 6 nhóm tài liệu cố định
- Giới hạn tải lên, số tài liệu xử lý song song
- Cấu hình OpenAI API
- Tham số xử lý (chunk size, overlap)
- Đường dẫn thư mục

### logging.py
Thiết lập logger cho ứng dụng:
- Format log thống nhất
- Console handler
- Cấu hình log level từ settings

### exceptions.py
Định nghĩa custom exceptions:
- `IngestionError`: Base exception
- `LoaderError`: Lỗi khi load document
- `ProcessingError`: Lỗi khi xử lý (chunking, cleaning)
- `EmbeddingError`: Lỗi khi tạo embeddings
- `RepositoryError`: Lỗi khi thao tác database
- `DocumentError` và các lớp con: lỗi nghiệp vụ CMS, map sang HTTP 404/409/413/415/422 trong `app/main.py`

## Sử dụng

```python
from app.core.config import settings
from app.core.logging import logger
from app.core.exceptions import LoaderError

logger.info("Processing document")
if error:
    raise LoaderError("Failed to load file")
```
