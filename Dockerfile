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
RUN groupadd --system etluser && useradd --system --gid etluser --home-dir /app etluser \
    && mkdir -p /app/model /app/data && chown -R etluser:etluser /app/model /app/data
USER etluser

EXPOSE 8002
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
