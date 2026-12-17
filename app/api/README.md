# API Package

FastAPI endpoints cho CMS. Người gọi duy nhất là Backend: Backend kiểm quyền admin rồi gọi sang đây với header `X-Internal-Key`. Bảng endpoint đầy đủ nằm ở README gốc.

## Files

| File | Nội dung |
|---|---|
| `deps.py` | `verify_internal_key` (áp cho mọi route `/v1`), `get_document_service` (lấy từ `app.state`) |
| `v1/__init__.py` | Gom router; mọi route `/v1` cần key |
| `v1/documents/routes.py` | Tải lên, danh sách, chi tiết, sửa, đăng/gỡ, xử lý lại, xóa, tải file gốc, xem đoạn |
| `v1/search/routes.py` | `POST /v1/search`: thử tra cứu như agent (mặc định chỉ tài liệu `published`) |
| `v1/admin/routes.py` | `GET /v1/categories`, `GET /v1/stats` |
| `v1/ingest/endpoints.py` | `POST /v1/ingest/` (legacy, cho script): nạp và xử lý đồng bộ |

- Logic nằm trong `app/services/documents/document_service.py`; route chỉ đọc request và gọi service.
- Lỗi nghiệp vụ là các lớp `DocumentError` trong `app/core/exceptions.py`. `app/main.py` đổi chúng thành mã HTTP 404/409/413/415/422.
