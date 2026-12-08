# Model Directory

Thư mục chứa Sherpa-ONNX ASR model files.

## Nhiệm vụ

- Lưu trữ ONNX model files cho ASR (Automatic Speech Recognition)
- Được load bởi `app/services/asr/sherpa_loader.py`
- Sử dụng singleton pattern để load một lần và reuse

## Files cần thiết

- `encoder-epoch-20-avg-10.int8.onnx`: Encoder model
- `decoder-epoch-20-avg-10.int8.onnx`: Decoder model
- `joiner-epoch-20-avg-10.int8.onnx`: Joiner model
- `config.json`: Token configuration (đã rename từ tokens.txt)
- `bpe.model`: BPE model (nếu có)

## Lưu ý

- Model files rất lớn nên không được commit vào Git (đã ignore trong .gitignore)
- Files phải được download riêng và đặt vào thư mục này
- Docker compose mount `./model:/app/model` để containers có thể truy cập
- Model được load lazy (chỉ khi cần) để tối ưu memory
