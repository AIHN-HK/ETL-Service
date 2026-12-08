# Services Package

Package chứa các services xử lý business logic cho ingestion pipeline.

## Nhiệm vụ

- Load và xử lý documents (PDF, audio)
- Trích xuất và làm sạch văn bản
- Chia nhỏ và tạo embeddings
- Điều phối toàn bộ ETL pipeline

## Sub-packages

### asr/
Audio transcription sử dụng Sherpa-ONNX:
- `audio_utils.py`: Preprocessing audio (convert format, normalize)
- `sherpa_loader.py`: Load ASR models (singleton pattern)
- `transcriber.py`: Transcribe audio thành text

### embedding/
Tạo embeddings bằng OpenAI:
- `embedder.py`: OpenAI embedder implementation

### ingestion/
Điều phối ETL pipeline:
- `ingestion_service.py`: Main service orchestrate toàn bộ flow

### loaders/
Loaders cho các loại files:
- `base.py`: Abstract base class
- `pdf_loader.py`: Load và extract text từ PDF
- `audio_loader.py`: Load và transcribe audio

### processing/
Xử lý văn bản:
- `cleaner.py`: Làm sạch và normalize text
- `chunker.py`: Chia văn bản thành chunks
- `deduplicator.py`: Loại bỏ chunks trùng lặp

## Sử dụng

```python
from app.services.ingestion import IngestionService
from app.schemas import IngestRequest

service = IngestionService()
request = IngestRequest(source="file.pdf", type="pdf")
result = await service.ingest(request)
```

## Luồng xử lý

1. Load document (PDFLoader hoặc AudioLoader)
2. Clean text (TextCleaner)
3. Chunk text (Chunker)
4. Deduplicate (Deduplicator)
5. Generate embeddings (OpenAIEmbedder)
6. Save to databases (repositories)
