# KnowFlow AI

**Enterprise RAG Knowledge Assistant** — hybrid search, document intelligence, and source-grounded AI answers.

KnowFlow AI lets authenticated users upload knowledge documents, index them into searchable chunks, and ask questions answered from retrieved source material.

## Stack

- React, TypeScript, Vite
- Python, FastAPI, SQLAlchemy
- PostgreSQL + pgvector
- OpenAI embeddings and chat completions
- Hybrid vector similarity + PostgreSQL full-text retrieval
- Server-Sent Events (SSE) streaming
- Docker and GitHub Actions CI

## Capabilities

- PDF, DOCX, and TXT extraction
- Configurable chunk size and overlap
- Embedding generation in batches
- Per-user document isolation and JWT authentication
- Weighted hybrid retrieval (semantic + lexical)
- Grounded answers with source labels and document/page references
- Streaming responses, document library, and deletion

## Cloud-first usage

No local installation is required to use a deployed instance. Open the hosted URL in a browser, create an account, upload documents, and ask questions. For optional development, Docker Compose is provided.

## Configuration

Copy `.env.example` into your deployment environment and configure `DATABASE_URL`, `OPENAI_API_KEY`, and a strong `JWT_SECRET`. The default embedding model is `text-embedding-3-small` with 1536 dimensions; the chat model is configurable through `OPENAI_CHAT_MODEL`.

**Cost notice:** PostgreSQL hosting and OpenAI API usage may be billable. Nothing is provisioned automatically. Review pricing and approve any paid services before deployment.

## Run with Docker

```bash
docker compose up --build
```

Then open `http://localhost:8000`.

## Project status

Initial end-to-end scaffold. Review [DEPLOYMENT.md](DEPLOYMENT.md) and the production-hardening checklist before exposing it to real users. Schema creation currently runs at startup; add Alembic migrations before production schema changes.

## License

MIT
