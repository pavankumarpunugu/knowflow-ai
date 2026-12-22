# KnowFlow AI

**Enterprise RAG Knowledge Assistant** — hybrid search, document intelligence, and source-grounded AI answers.

KnowFlow AI lets authenticated users upload knowledge documents, index them into searchable chunks, and ask questions answered from retrieved source material.

## Stack

- React, TypeScript, Vite
- Python, FastAPI, SQLAlchemy
- PostgreSQL + pgvector
- Groq chat completions for answer generation
- FastEmbed local embeddings (all-MiniLM-L6-v2, 384 dimensions)
- Hybrid vector similarity + PostgreSQL full-text retrieval
- Server-Sent Events (SSE) streaming
- Docker and GitHub Actions CI

## Capabilities

- PDF, DOCX, and TXT extraction
- Configurable chunk size and overlap
- Local embedding generation in batches (no embedding API key)
- Per-user document isolation and JWT authentication
- Weighted hybrid retrieval (semantic + lexical)
- Strict document-grounded answers: responses are limited to evidence retrieved from the user's uploaded documents
- Permission-based web fallback: asks before searching the public web when uploaded documents lack an answer
- Separate document and web citations, with external web links
- Prompt-injection-aware source handling and safety guardrails
- Lightweight RAG evaluation metrics and regression tests
- Explicit abstention when neither approved source provides evidence
- Clickable document citations that jump to the supporting source passage
- Persistent per-user conversation history with new chats, reopen, rename, and delete
- Markdown-rendered streaming responses, document library, and deletion

## Privacy and safety behavior

- Uploaded-document answers are attempted first; public web search is never automatic.
- If the library does not contain enough evidence, KnowFlow asks permission before searching the web.
- A web search is run only after an explicit confirmation in the same conversation. Web citations are labelled separately from document citations.
- Search queries are sent to the configured public search provider only after consent; uploaded document contents are not submitted as search queries.
- Retrieved document and web excerpts are treated as untrusted reference data to reduce prompt-injection risk.
- File uploads are size-limited and validated by extension and basic file structure before extraction.
- Safety instructions prohibit assistance with harmful or unauthorized activity. These guardrails reduce risk but do not guarantee perfect detection.

## Cloud-first usage

No local installation is required to use a deployed instance. Open the hosted URL in a browser, create an account, upload documents, and ask questions. For optional development, Docker Compose is provided.

## Configuration

Configure `DATABASE_URL`, `GROQ_API_KEY`, and a strong `JWT_SECRET` in your deployment environment. The Groq chat model defaults to `openai/gpt-oss-20b`. Embeddings are generated locally by FastEmbed using `sentence-transformers/all-MiniLM-L6-v2`; no separate embedding API credential is required.

**Cost notice:** Groq usage is subject to its current plan and limits. PostgreSQL hosting and Render hosting may be billable. Local embedding inference consumes backend CPU and memory. Nothing is provisioned automatically; review pricing and approve paid services before deployment.

## Run with Docker

```bash
docker compose up --build
```

Then open `http://localhost:8000`.

## Project status

Initial end-to-end scaffold. Review [DEPLOYMENT.md](DEPLOYMENT.md) and the production-hardening checklist before exposing it to real users. Schema creation currently runs at startup; add Alembic migrations before production schema changes.

---

Copyright © 2026 Pavan Kumar. All rights reserved.
