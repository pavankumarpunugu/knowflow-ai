# KnowFlow AI

Enterprise RAG Knowledge Assistant with hybrid retrieval, document intelligence, and source-grounded answers.

KnowFlow AI lets authenticated teams upload knowledge documents, index them into searchable chunks, and ask questions answered from retrieved source material.

## Architecture

- **Frontend:** React, TypeScript, Vite
- **API:** Python, FastAPI, SQLAlchemy
- **Storage:** PostgreSQL with pgvector
- **Retrieval:** Vector similarity + PostgreSQL full-text search (hybrid retrieval)
- **AI:** OpenAI embeddings and chat completions
- **Delivery:** Server-Sent Events (SSE) streaming
- **Deployment:** Docker; Render-compatible single web service

## Cloud-first setup

No local installation is required to use a deployed instance. For development, the repository includes Docker Compose as an optional path. Deploying requires your own PostgreSQL database with pgvector and OpenAI API key. No paid resources are provisioned automatically.

1. Copy `.env.example` to `.env` in your deployment environment.
2. Set `OPENAI_API_KEY`, `DATABASE_URL`, and a strong `JWT_SECRET`.
3. Build and run with Docker, or deploy using the included `render.yaml` after reviewing its settings.
4. Open the web app, create an account, upload documents, and ask grounded questions.

## Features

- PDF, DOCX, and TXT ingestion
- Chunking with configurable overlap
- Per-user document isolation
- Hybrid semantic and lexical retrieval
- Source references in answers
- Streaming chat responses
- JWT authentication
- Health endpoint and automated tests

## Important configuration

The default embedding model is `text-embedding-3-small` (1536 dimensions). The chat model is configurable through `OPENAI_CHAT_MODEL`. Never commit real credentials. The initial schema is created at application startup; production deployments should use managed migrations before evolving the schema.

## Project status

Initial implementation scaffold. Review `DEPLOYMENT.md` for cloud deployment and configuration notes.

## License

MIT
