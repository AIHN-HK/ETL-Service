# Knowledge Ingestion Service (ETL + API cho CMS)

Service này nạp tài liệu tri thức cho RAG: PDF, DOCX, audio, video, FAQ JSON. Nó chia văn bản thành đoạn, tạo embedding và ghi vào Qdrant, đồng thời giữ hồ sơ tài liệu trong MongoDB. Đây là lõi của trang **CMS quản lý tri thức**.

- **Không tự giữ hạ tầng.** Mongo và Qdrant là của AI-Service (`chatbot-service`): ETL ghi, AI-Service đọc.
- **Backend là cổng vào.** Trang CMS gọi Backend, Backend kiểm vai trò admin rồi gọi sang ETL với header `X-Internal-Key`. Frontend không gọi thẳng ETL.

```
CMS (Frontend) ──► Backend (kiểm admin) ──X-Internal-Key──► ETL :8001
                                                             │ file gốc  → data/files/
                                                             │ hồ sơ     → Mongo  chatbot_mongo / knowledge_ingestion.documents
                                                             │ đoạn+vector → Qdrant chatbot_qdrant / knowledge_vectors
AI-Service ── đọc Qdrant (lọc status = published) ◄──────────┘
```

## Công nghệ

- Python 3.11, FastAPI
- MongoDB (Motor), Qdrant (`AsyncQdrantClient`)
- OpenAI `text-embedding-3-small` (1536 chiều, phải khớp AI-Service)
- Sherpa-ONNX để chép audio; `gpt-4o-mini` thêm dấu câu

## Luồng xử lý

```
Tải lên → lưu file gốc (sha256 chống trùng) → status processing
       → [chạy nền] Loader → Clean → Chunk (1000/200) → Dedup → Embed → Qdrant
       → status draft  (lỗi → failed + error)
draft ⇄ published   (đăng / gỡ: chỉ đổi status trong Mongo và payload Qdrant, không embed lại)
reprocess: draft | failed | published → processing → draft (phải đăng lại)
```

- Làm sạch (`TextCleaner`) chỉ gộp khoảng trắng và đổi icon gạch đầu dòng của PDF thành ` - `. Các icon này là ký tự vùng riêng `U+E000–F8FF`, gặp `U+E12C`, `U+F0B7`. Giữ nguyên chữ hoa, dấu câu và từ ngữ.
- FAQ JSON (danh sách `{question, answer, topic}`): mỗi câu hỏi là một đoạn.
- Đoạn chỉ xem được, không sửa. Muốn sửa nội dung thì sửa file rồi tải lại, hoặc dùng `reprocess`.
- Service khởi động lại giữa chừng thì tài liệu còn `processing` chuyển thành `failed`; bấm xử lý lại.

**Payload mỗi đoạn trong Qdrant:** `doc_id, chunk_id, chunk_index, content, title, source_type, category, tags, status, created_at`. Có index keyword cho `doc_id, status, category, tags, source_type`.

**Contract với AI-Service:** tool `search_knowledge` (`chatbot-service/app/services/knowledge/search.py`) đọc collection này.
- **Bên đọc chỉ được dùng điểm có `status = "published"`.**
- Hai phía phải dùng cùng model embedding. Đổi model thì xóa collection rồi `reprocess` toàn bộ tài liệu.
- Payload không còn trường `source` (đường dẫn file) như bản cũ.

**Nhóm tài liệu** (cố định trong `app/core/config.py`, `CATEGORIES`):

| Mã | Nhãn |
|---|---|
| `nghe` | Thông tin nghề |
| `nganh_truong` | Ngành, trường, tuyển sinh |
| `ky_nang` | Kỹ năng |
| `faq` | Hỏi đáp (FAQ) |
| `tu_van_mau` | Buổi tư vấn mẫu |
| `khac` | Khác |

## API

- Mọi route `/v1` cần header `X-Internal-Key`. Khi `INTERNAL_API_KEY` để trống thì các route này chỉ mở lúc `APP_ENV=development`.
- Swagger: `http://localhost:8001/v1/docs`.

| Method | Path | Việc |
|---|---|---|
| `POST` | `/v1/documents` | multipart: `file`, `category`, `title?`, `tags?` (phẩy), `description?`. Trả **202**, xử lý chạy nền |
| `GET` | `/v1/documents` | `status`, `category`, `source_type`, `q` (tên), `page`, `size≤100`; mới nhất trước |
| `GET` | `/v1/documents/{id}` | Chi tiết (theo dõi `status`, `error`, `chunks_count`) |
| `PATCH` | `/v1/documents/{id}` | `title`, `description`, `category`, `tags` (đồng bộ sang Qdrant) |
| `POST` | `/v1/documents/{id}/publish` | `draft` → `published` |
| `POST` | `/v1/documents/{id}/unpublish` | `published` → `draft` |
| `POST` | `/v1/documents/{id}/reprocess` | Xử lý lại từ file gốc, trả 202 |
| `DELETE` | `/v1/documents/{id}` | Xóa Mongo, Qdrant, file gốc. Trả 204 |
| `GET` | `/v1/documents/{id}/file` | Tải file gốc |
| `GET` | `/v1/documents/{id}/chunks` | `offset`, `limit≤200`; chỉ đọc |
| `POST` | `/v1/search` | `{query, top_k≤20, category?, source_type?, status="published"}`; `status: null` để tìm mọi trạng thái |
| `GET` | `/v1/stats` | Đếm theo trạng thái, nhóm, loại; tổng đoạn |
| `GET` | `/v1/categories` | Danh sách nhóm |
| `POST` | `/v1/ingest/` | Cho script: nạp và xử lý **đồng bộ**, trả `IngestResult`; tài liệu ở `draft` |
| `GET` | `/health` | Kiểm tra thật Mongo và Qdrant; 503 nếu một bên lỗi. Không cần key |

**Đuôi file hỗ trợ:**
- `.pdf`, `.docx`, `.txt`, `.md` (UTF-8);
- `.mp3`, `.wav`, `.m4a` (audio), `.mp4` (video);
- `.json` (FAQ).

**Mã lỗi:**

| Mã | Khi nào |
|---|---|
| 404 | Không có tài liệu |
| 409 | Trùng file (`existing_id`), hoặc sai trạng thái (`status`) |
| 413 | File quá `MAX_UPLOAD_MB` |
| 415 | Đuôi file không hỗ trợ |
| 422 | Dữ liệu sai: nhóm lạ, file rỗng… |

Body lỗi có dạng `{"detail": "...", ...}`.

## Chạy

**Docker** (cách đang dùng, Docker chạy trong WSL):

```bash
# 1. Hạ tầng của AI-Service
cd ../chatbot-service && docker compose up -d mongodb qdrant
# 2. ETL, nối vào mạng chatbot-service_chatbot_network
cd ../knowledge-ingestion-service
cp .env.example .env   # điền OPENAI_API_KEY, user/pass Mongo giống chatbot-service/.env
docker compose up -d --build
curl localhost:8001/health
```

**Thử nhanh:**

```bash
curl -F file=@data/QA/FAQ_30_QUESTIONS.json -F category=faq localhost:8001/v1/documents
curl localhost:8001/v1/documents/<id>                 # đợi status = draft
curl -X POST localhost:8001/v1/documents/<id>/publish
curl -H 'Content-Type: application/json' -d '{"query":"chọn ngành hay chọn trường trước"}' localhost:8001/v1/search
```

**Nạp hàng loạt dữ liệu mẫu** (`data/PDF`, `data/QA`, `data/Audio`): gọi `POST /v1/documents` cho từng file, chờ `status` rời `processing`, rồi `POST /v1/documents/{id}/publish`.
- Trùng file thì nhận 409 kèm `existing_id`, nên chạy lại không sinh bản trùng.
- Audio chép lời trên CPU, mỗi file khoảng 13 phút mất vài phút, chạy tối đa `PROCESS_CONCURRENCY` file cùng lúc.

**Lưu ý khi chạy trong WSL:**
- Container chỉ sống khi còn một tiến trình `wsl`. Khi nạp lâu, giữ một lệnh `wsl -e sleep 3600` chạy nền.
- Máy ngủ có thể làm đứt kết nối của script đang chạy (server vẫn xử lý tiếp) và làm đồng hồ trong WSL lệch.
- Chạy `uvicorn` trên Windows thì không tới được `chatbot_mongo`/`chatbot_qdrant`, vì cổng chỉ mở trong WSL. Nên chạy service trong compose.

**Test:**

```bash
python -m venv .venv && .venv\Scripts\activate     # Windows dùng được Python 3.12; image Docker là 3.11
pip install -r requirements-dev.txt
python -m pytest -q        # tests/unit: Mongo, Qdrant, embedding đều giả, không cần mạng
```

Các file `tests/test_*.py` cũ cần dịch vụ thật, không chạy trong bộ unit.

## Cấu trúc

```
app/
├── main.py              # create_app(), lifespan, /health, map lỗi → HTTP
├── api/
│   ├── deps.py          # X-Internal-Key, lấy DocumentService
│   └── v1/              # documents/, search/, admin/ (stats, categories), ingest/ (legacy)
├── core/                # config (CATEGORIES), logging, exceptions
├── database/            # mongodb.py (DocumentRepository), qdrant.py (VectorRepository)
├── schemas/             # document.py, ingest_result.py
└── services/
    ├── documents/       # DocumentService: vòng đời tài liệu
    ├── ingestion/       # IngestionService: file → đoạn → vector
    ├── loaders/         # PDF, DOCX, Audio, Video
    ├── processing/      # clean, chunk, dedup
    ├── embedding/       # OpenAI embedder
    └── asr/             # Sherpa-ONNX, VAD, khôi phục dấu câu
archive/                 # Elasticsearch, setup hạ tầng riêng, tài liệu cũ (không dùng)
```

## Triển khai

Nhóm tự host bằng Docker Compose, không có CI/CD.

1. Chạy `mongodb` và `qdrant` trong `chatbot-service/` trước. Compose đó tạo mạng `chatbot-service_chatbot_network` mà ETL dùng.
2. Điền `.env` theo `.env.example`. Đặt `INTERNAL_API_KEY` trùng với key Backend gửi sang; để trống thì `/v1` mở cho mọi người gọi khi `APP_ENV=development`, còn lại trả 503.
3. Chạy `docker compose up -d --build`, rồi kiểm tra `curl localhost:8001/health`.

Cập nhật bản mới: `git pull` rồi chạy lại bước 3.


### Giới hạn vận hành

- Chạy một replica, một Uvicorn worker. Các chuyển trạng thái Mongo/Qdrant có CAS và thao tác bù trừ; không phải giao dịch phân tán. Khi cả kho chính và thao tác bù trừ lỗi, cần kiểm tra log và xử lý lại tài liệu. Startup chỉ đánh dấu job `processing` có `updated_at` cũ hơn 30 phút; deadline job 15 phút gồm thời gian đợi semaphore. Lỗi mất tiến trình trước ngưỡng cần operator kiểm tra.
- Ảnh Docker chạy bằng `etluser`, mặc định cổng 8002 (Compose riêng vẫn có lệnh ghi đè cổng 8001). Volume bind mount `data` phải cho UID/GID của `etluser` quyền ghi, không dùng `chmod 777`. Nếu xóa metadata đã commit nhưng xóa file thất bại, log chứa ID orphan để operator dọn đúng file. Khi insert Mongo timeout, bị hủy hoặc mất xác nhận, ETL giữ file và log ID để đối soát; không xóa file nếu chưa xác nhận được trạng thái bản ghi.
- `requirements.txt` khai báo dependency trực tiếp, chưa phải lock đầy đủ. Build production cần lock transitive đã xác minh trên nền tảng đích.
