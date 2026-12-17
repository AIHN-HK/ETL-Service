# Services Package

## documents/
`DocumentService`: vòng đời tài liệu của CMS.
- Tải lên: lưu file gốc vào `data/files/`, chống trùng bằng sha256.
- Chạy pipeline nền (semaphore `PROCESS_CONCURRENCY`).
- Đăng/gỡ, sửa thông tin, xử lý lại, xóa, thử tra cứu, thống kê.
- Lúc khởi động: tạo index, chuyển tài liệu `processing` bị treo sang `failed`.

## ingestion/
`IngestionService`: pipeline thuần, không lưu gì.
- `build_chunks(source_type, path)`: Loader → `TextCleaner` → `Chunker` → `Deduplicator`. FAQ JSON thì mỗi câu hỏi là một đoạn.
- `embed(chunks)`: OpenAI embedding, tạo lazily.

## loaders/
`base.py` (abstract `Loader`), `pdf_loader.py` (PyMuPDF), `docx_loader.py`, `text_loader.py` (.txt/.md UTF-8), `audio_loader.py` (Sherpa-ONNX + dấu câu bằng GPT), `video_loader.py` (ffmpeg tách audio).
- Các bước nặng CPU của audio/video chạy qua `asyncio.to_thread` để API không bị đứng.

## processing/
`cleaner.py` (gộp khoảng trắng), `chunker.py` (RecursiveCharacterTextSplitter, 1000/200), `deduplicator.py`.

## embedding/
`embedder.py`: `OpenAIEmbedder`, chia lô 20 đoạn, chạy song song có giới hạn (`CONCURRENCY_LIMIT`).

## asr/
Tiền xử lý audio, VAD (Silero), Sherpa-ONNX, khôi phục dấu câu.
