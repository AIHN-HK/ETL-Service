FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create model directory (for Sherpa-ONNX models)
RUN mkdir -p /app/model

# Default command (có thể override trong docker-compose.yml)
# CMD được set trong docker-compose.yml để flexible hơn
CMD ["python", "--version"]