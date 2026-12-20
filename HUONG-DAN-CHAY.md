# Hướng dẫn chạy AIHN bằng lệnh

Tài liệu này hướng dẫn chạy toàn bộ hệ thống trên một máy Windows, từng bước một. Đã kiểm tra chạy được ngày 2026-12-20.

| Service | Thư mục | Chạy bằng | Cổng |
|---|---|---|---|
| AI-Service (agent chat) | `chatbot-service/` | Docker compose trong WSL | 8000 |
| ETL-Service (kho tri thức) | `knowledge-ingestion-service/` | Docker compose trong WSL | 8001 |
| Backend (API) | `Backend/` | Docker compose trong WSL | 3000 |
| Frontend (web) | `Frontend/` | `pnpm dev` trên Windows | 5173 |

**Thứ tự bắt buộc:** AI-Service → ETL → Backend → Frontend. ETL và Backend nối vào mạng Docker `chatbot-service_chatbot_network` do AI-Service tạo ra.

---

## Bước 0. Cài đặt một lần

- WSL (Ubuntu), cài Docker Engine **bên trong WSL**, không dùng Docker Desktop. Kiểm tra:
  ```bash
  wsl -e bash -lc "docker --version && docker compose version"
  ```
- Node.js 24 và pnpm 10 trên Windows. Kiểm tra: `node -v` và `pnpm -v`.
- Clone đủ 4 repo vào cùng một thư mục `Workspace/`:
  ```bash
  git clone https://github.com/AIHN-HK/Ai-Service-.git chatbot-service
  git clone https://github.com/AIHN-HK/ETL-Service.git knowledge-ingestion-service
  git clone https://github.com/AIHN-HK/Backend.git Backend
  git clone https://github.com/AIHN-HK/Frontend.git Frontend
  ```

Các lệnh dưới đây dùng đường dẫn của máy hiện tại. Máy khác thì sửa biến `W` cho đúng.

```bash
# Đường dẫn Workspace nhìn từ trong WSL
W=/mnt/c/Users/ADMIN/OneDrive/Documents/PtitCareer/Workspace
```

## Bước 1. Tạo file `.env` (một lần)

Repo không chứa `.env` vì file này có secret. Chép từ `.env.example` rồi điền giá trị:

| Repo | Lệnh | Phải điền |
|---|---|---|
| `chatbot-service` | `cp .env.example .env` | `OPENAI_API_KEY`, `TAVILY_API_KEY` (để tra web). `MONGODB_URI` và `KNOWLEDGE_QDRANT_URL` để tên container (`chatbot_mongo`, `chatbot_qdrant`) |
| `knowledge-ingestion-service` | `cp .env.example .env` | `OPENAI_API_KEY`. `MONGODB_URI`, `QDRANT_URL` trỏ `chatbot_mongo`, `chatbot_qdrant` |
| `Backend` | `cp .env.example .env` | `JWT_ACCESS_SECRET`, `JWT_REFRESH_SECRET`, và 3 dòng nối service ở dưới |
| `Frontend` | `cp .env.example .env.local` | Giữ `VITE_API_ORIGIN=http://localhost:3000` |

Ba dòng nối service trong `Backend/.env`:

```env
AI_WS_URL=ws://chatbot_api:8000
AI_HTTP_URL=http://chatbot_api:8000
ETL_HTTP_URL=http://knowledge_etl:8001
```

`INTERNAL_API_KEY` để trống được khi chạy dev. Lên môi trường thật thì đặt **cùng một giá trị** ở cả Backend, AI-Service và ETL.

## Bước 2. Giữ WSL luôn chạy

Container chỉ sống khi còn một tiến trình WSL. Mở **một cửa sổ terminal riêng**, chạy lệnh dưới đây và để nguyên cửa sổ đó:

```bash
wsl -e sleep infinity
```

## Bước 3. Chạy AI-Service (Mongo, Redis, Qdrant, app)

```bash
wsl -e bash -lc "cd $W/chatbot-service && docker compose up -d --build"
```

Kiểm tra (đợi khoảng 20 giây):

```bash
curl localhost:8000/health
# {"status":"healthy",...,"mongodb":"connected","redis":"connected","llm":"configured"}
```

## Bước 4. Chạy ETL-Service

```bash
wsl -e bash -lc "cd $W/knowledge-ingestion-service && docker compose up -d --build"
curl localhost:8001/health
# {"status":"healthy","mongo":true,"qdrant":true}
```

Swagger của ETL: http://localhost:8001/v1/docs

## Bước 5. Chạy Backend (Postgres, Redis, migrate, app)

```bash
wsl -e bash -lc "cd $W/Backend && docker compose -f docker-compose.yml -f docker-compose.ai.yml up -d --build"
curl localhost:3000/api/v1/health
# {"status":200,"data":{"status":"ok",...}}
```

- `docker-compose.ai.yml` nối Backend vào mạng của AI-Service. **Không bỏ file này**, thiếu nó thì chat và trang Hành trình không chạy.
- Service `setup` tự chạy `prisma migrate deploy` và seed dữ liệu tham chiếu (câu hỏi Holland, nghề) rồi thoát. Thoát với mã 0 là đúng.

## Bước 6. Seed tài khoản demo (chỉ lần đầu)

```bash
wsl -e bash -lc "cd $W/Backend && docker compose run --rm setup pnpm exec prisma db seed -- --demo"
```

Lệnh này tạo 2 tài khoản bên dưới. Seed demo bị chặn khi `NODE_ENV=production`.

Muốn có thêm một học sinh đã làm bài trắc nghiệm, chạy trên Windows trong `Backend/`:

```bash
pnpm install
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/backend_api?schema=public" pnpm run student:seed-test
```

## Bước 7. Chạy Frontend

```bash
cd Frontend
pnpm install
pnpm dev
```

Mở http://localhost:5173

## Bước 8. Tài khoản đăng nhập

| Vai trò | Email | Mật khẩu | Ghi chú |
|---|---|---|---|
| Admin | `admin.demo@aihn.test` | `AihnDemo!2026` | Vào `/admin`: tổng quan, kho tài liệu, thử tra cứu |
| Học sinh | `student.demo@aihn.test` | `AihnDemo!2026` | Có sẵn kết quả Holland mẫu |
| Học sinh | `student.test@aihn.vn` | `Student@123456` | Tạo bằng `student:seed-test` ở bước 6 |

Mật khẩu demo lấy từ `SEED_DEMO_PASSWORD` trong `Backend/.env`; để trống thì dùng `AihnDemo!2026`.

Luồng học sinh: đăng nhập → làm trắc nghiệm (bắt buộc trước khi chat) → **Hành trình** → **Trò chuyện**. Điều học sinh kể trong chat được ghi vào trang Hành trình sau vài giây.

## Bước 9. Kiểm tra nhanh cả hệ thống

```bash
wsl -e bash -lc "docker ps --format '{{.Names}}\t{{.Status}}'"
```

Phải có đủ 8 container ở trạng thái `Up` (healthy): `chatbot_api`, `chatbot_mongo`, `chatbot_redis`, `chatbot_qdrant`, `knowledge_etl`, `backend-app-1`, `backend-postgres-1`, `backend-redis-1`.

Đăng nhập admin rồi vào **Tổng quan → Tình trạng dịch vụ**: Backend, Trợ lý AIHN, Kho tri thức đều phải là "up".

## Dừng hệ thống

```bash
wsl -e bash -lc "cd $W/Backend && docker compose -f docker-compose.yml -f docker-compose.ai.yml down"
wsl -e bash -lc "cd $W/knowledge-ingestion-service && docker compose down"
wsl -e bash -lc "cd $W/chatbot-service && docker compose down"
```

Dừng Backend và ETL **trước** AI-Service, vì hai service này đang dùng mạng của AI-Service. Thêm `-v` vào `down` sẽ **xóa luôn dữ liệu** (DB, kho tri thức). Chỉ dùng khi muốn làm lại từ đầu.

## Cập nhật code mới rồi chạy lại

```bash
git -C chatbot-service pull && git -C knowledge-ingestion-service pull && git -C Backend pull && git -C Frontend pull
```

Sau đó chạy lại bước 3, 4, 5 (có `--build`) và bước 7.

## Lỗi thường gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `backend-app-1` Exited (1), log báo `Can't reach database server at postgres:5432` | Khởi động lại WSL, Postgres chưa sẵn sàng | Chạy lại lệnh bước 5 |
| ETL log `Name or service not known: chatbot_mongo` | Chạy ETL trước AI-Service | Chạy bước 3, rồi chạy lại bước 4 |
| `network chatbot-service_chatbot_network not found` | AI-Service chưa chạy | Chạy bước 3 trước |
| Container tự tắt | Không còn tiến trình WSL | Giữ cửa sổ của bước 2 |
| Chat báo phải làm trắc nghiệm (`ASSESSMENT_REQUIRED`) | Học sinh chưa làm bài | Làm bài ở trang Trắc nghiệm |
| Trang kho tài liệu của admin lỗi | Thiếu `ETL_HTTP_URL` trong `Backend/.env` | Thêm dòng ở bước 1, chạy lại bước 5 |
| Chat bị kẹt "đang trả lời" sau khi WSL tắt giữa chừng | Khóa Redis của học sinh còn giữ | Đợi khoảng 3 phút |
| Web gọi API bị CORS | `CORS_ORIGINS` trong `Backend/.env` thiếu `http://localhost:5173` | Thêm vào, chạy lại bước 5 |

## Chạy test

```bash
# AI-Service (trong chatbot-service/)
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/unit -q

# ETL (trong knowledge-ingestion-service/)
.venv/Scripts/python.exe -m pytest -q

# Backend (trong Backend/): typecheck, lint, test, build
pnpm run check

# Frontend (trong Frontend/)
pnpm run typecheck && pnpm run lint && pnpm run test:unit
pnpm exec playwright test tests/e2e/journey-page.spec.ts   # e2e trang Hành trình
```
