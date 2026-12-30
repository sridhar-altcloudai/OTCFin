# Stage 1: Build React (Vite + TypeScript) frontend
FROM node:20-slim AS frontend-builder

WORKDIR /frontend
COPY frontend-react/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend-react/ ./
RUN npm run build

# Stage 2: Python 3.12 FastAPI + python-calamine runtime
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app
COPY frontend ./frontend
COPY --from=frontend-builder /frontend/dist ./frontend-react/dist
COPY scripts ./scripts
COPY tests ./tests

# Generate all 3 default reference templates and runtime directories
RUN mkdir -p uploads reports data templates/reference && \
    python scripts/generate_reference_template.py

# Create non-root runtime user
RUN useradd --create-home --shell /bin/bash appuser && \
    chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
