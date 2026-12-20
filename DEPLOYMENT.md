# Deployment guide

## Required services and credentials

KnowFlow AI needs PostgreSQL with the pgvector extension and an OpenAI API key for embeddings and chat completions. These services may incur charges. Review provider pricing and select your own plans before provisioning anything. This repository does not create a database, purchase API credits, or deploy automatically.

Set the following environment variables in the deployment dashboard:

- `DATABASE_URL`: SQLAlchemy psycopg URL, e.g. `postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME`.
- `OPENAI_API_KEY`: secret API key; never commit it.
- `JWT_SECRET`: long random signing secret.
- `OPENAI_CHAT_MODEL`: defaults to `gpt-4o-mini`.
- `OPENAI_EMBEDDING_MODEL`: defaults to `text-embedding-3-small` (1536 dimensions).
- `CORS_ORIGINS`: exact frontend origin(s), comma-separated.

## Render deployment

1. Open Render and create a new Blueprint using this repository.
2. Review the selected service plan and estimated cost before confirming.
3. Add `DATABASE_URL` and `OPENAI_API_KEY` as secret environment variables.
4. Set `JWT_SECRET` to a long random value (the Blueprint can generate one).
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
- Configure upload size limits, retention, and deletion policies.
- Consider encrypted object storage for retaining original files; this version stores extracted text and embeddings only.
- Add request rate limits, audit events, structured logs, monitoring, and a formal evaluation dataset before production use.
- Rotate JWT secrets deliberately; rotation invalidates existing sessions.
