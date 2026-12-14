# Backend image: FastAPI + ingestion pipeline. Build context is the repository root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# CPU-only PyTorch keeps the image small (the default Linux wheel bundles CUDA libraries).
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
RUN pip install torch==2.15.0 --index-url ${TORCH_INDEX_URL}

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY pyproject.toml README.md alembic.ini ./
COPY src ./src
COPY backend ./backend
COPY migrations ./migrations
COPY configs ./configs
COPY scripts ./scripts
COPY data ./data
RUN pip install --no-deps . \
    && useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/storage/documents /app/reports /app/artifacts/intent \
    && mkdir -p /home/appuser/.cache/huggingface \
    && chown -R appuser:appuser /app/storage /app/reports /app/artifacts /app/data/documents/corpus \
       /home/appuser/.cache

USER appuser
ENV EM_STORAGE_DIR=/app/storage/documents \
    EM_PROJECT_ROOT=/app \
    HF_HOME=/home/appuser/.cache/huggingface

# Bake the embedding model and the reranker into the image so the container works offline
# and the first query does not wait for downloads.
# Build with --build-arg PRELOAD_MODEL=false to download them on first use instead.
ARG PRELOAD_MODEL=true
ARG EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
ARG RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
RUN if [ "$PRELOAD_MODEL" = "true" ]; then \
      python -c "from sentence_transformers import SentenceTransformer as S, CrossEncoder as C; S('${EMBEDDING_MODEL}'); C('${RERANKER_MODEL}')"; \
    fi
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

# Apply migrations, then serve. (One replica in dev; run migrations as a separate job when scaling.)
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
