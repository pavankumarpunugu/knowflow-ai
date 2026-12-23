# Deployment guide

## Required services and credentials

KnowFlow AI needs PostgreSQL with the pgvector extension and a Groq API key for answer generation. Embeddings run locally in the backend through FastEmbed, so no separate embedding API account or key is needed. Hosting and Groq usage may incur charges. Review provider pricing and select your own plans before provisioning anything. This repository does not create a database, purchase API credits, or deploy automatically.

Set the following environment variables in the deployment dashboard. The application validates upload, chunking, token-expiry, and embedding-dimension settings at startup.

- `DATABASE_URL`: SQLAlchemy psycopg URL, e.g. `postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME`.
- `GROQ_API_KEY`: secret Groq API key; never commit it.
- `JWT_SECRET`: cryptographically random signing secret with at least 32 characters. Production startup rejects the development default or a shorter secret.
- `GROQ_CHAT_MODEL`: defaults to `openai/gpt-oss-20b`.
- `EMBEDDING_MODEL`: defaults to `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions).
- `CORS_ORIGINS`: exact frontend origin(s), comma-separated.

The Docker build pre-downloads the default FastEmbed model into `/opt/fastembed-cache`; the cache is owned by the non-root runtime user. Inference still runs on the service CPU and consumes memory. If `EMBEDDING_MODEL` is changed from the default, rebuild the image with the matching model or ensure the runtime cache is writable and network access is available.

## Render deployment

1. Open Render and create a new Blueprint using this repository.
2. Review the selected service plan and estimated cost before confirming.
3. Add `DATABASE_URL` and `GROQ_API_KEY` as secret environment variables.
4. Set `JWT_SECRET` to a cryptographically random value of at least 32 characters (the Blueprint generates one).
5. Deploy and verify `/api/health` returns `{"status":"ok","service":"knowflow-api"}`.

The Blueprint intentionally does not provision PostgreSQL. Choose a database provider/plan with pgvector support separately. The Docker image builds the React application and serves it from the FastAPI origin.

## Docker (optional development path)

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:8000`. Local setup is optional; a deployed instance is accessed entirely in the browser.

## Production hardening checklist

- Use HTTPS, managed PostgreSQL, backups, and least-privilege database credentials.
- Add Alembic migrations before evolving production schemas; current startup creates tables but does not migrate them.
- Use a clean database or explicitly re-embed all existing chunks when changing embedding models or dimensions. The current schema expects 384-dimensional vectors.
- Configure upload size limits, retention, and deletion policies.
- Consider encrypted object storage for retaining original files; this version stores extracted text and embeddings only.
- The current login, registration, and chat rate limits use an in-memory sliding window per running process. This is suitable for the current single-instance demo but resets on restart and is not shared across multiple instances; use a shared limiter (for example, Redis) before horizontal scaling.
- Add audit events, structured logs, monitoring, and a formal evaluation dataset before production use.
- Rotate JWT secrets deliberately; rotation invalidates existing sessions.
