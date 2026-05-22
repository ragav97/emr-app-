FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential poppler-utils libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Warm-up: pre-download embedding model weights so first API call is fast
RUN python -c "from sentence_transformers import SentenceTransformer; \
    SentenceTransformer('BAAI/bge-base-en-v1.5')"

EXPOSE 8002

HEALTHCHECK --interval=30s --timeout=6s CMD python -c "import requests; \
    assert requests.get('http://localhost:8002/health', timeout=5).ok" || exit 1

CMD ["uvicorn", "rag_server:app", "--host", "0.0.0.0", "--port", "8002"]
