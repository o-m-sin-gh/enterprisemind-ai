# Backend image: FastAPI + ingestion pipeline. Build context is the repository root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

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
    && mkdir -p /app/storage/documents /app/reports \
    && chown -R appuser:appuser /app/storage /app/reports /app/data/documents/corpus

USER appuser
ENV EM_STORAGE_DIR=/app/storage/documents \
    EM_PROJECT_ROOT=/app
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

# Apply migrations, then serve. (One replica in dev; run migrations as a separate job when scaling.)
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
