# Frontend build stage
FROM node:22-alpine AS frontend-build
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
ENV EMBEDDING_CACHE_DIR=/opt/fastembed-cache
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir --no-deps fastembed==0.10.0
# KnowFlow uses FastEmbed's text-only API. Its optional image path is unused,
# so omit Pillow and install only the audited text/ONNX runtime dependencies.
# Pre-download the default embedding model at build time so first requests do
# not need network access or a cold model download on the Render instance.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='sentence-transformers/all-MiniLM-L6-v2', cache_dir='/opt/fastembed-cache')"
COPY backend/ ./backend/
COPY --from=frontend-build /web/dist ./backend/static
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /opt/fastembed-cache /home/appuser /app
ENV HOME=/home/appuser
USER appuser
EXPOSE 8000
WORKDIR /app/backend
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --no-proxy-headers"]
