# KnowFlow AI

**Enterprise RAG Knowledge Assistant** — upload private knowledge documents, retrieve relevant evidence with hybrid search, and receive source-grounded AI answers.

**Live demo:** https://knowflow-ai-1d5s.onrender.com  
**Repository:** https://github.com/pavankumarpunugu/knowflow-ai

## Product capabilities

- **Document ingestion:** PDF (selectable text), DOCX, and TXT uploads with validation, page-aware extraction, paragraph-aware chunking, and overlap. Default upload limit is 15 MB and each document is capped at 5,000 chunks to protect free-tier memory.
- **Document intelligence:** DOCX tables are extracted alongside paragraphs; scanned/image-only PDFs are detected and reported instead of being silently indexed as empty documents.
- **Local embeddings:** FastEmbed with `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions), so document embeddings do not require a separate embedding API.
- **Hybrid retrieval:** PostgreSQL full-text search combined with pgvector cosine similarity, HNSW vector indexing with iterative scans for owner-filtered searches, and GIN full-text indexing.
- **Grounded generation:** Groq chat completions receive retrieved evidence and produce answers with document/page citations; insufficient evidence is handled with an explicit abstention.
- **Consent-based web fallback:** the Knowledge Base is searched first. Public web search runs only after the user explicitly approves it, and web citations remain separate from document citations.
- **Streaming UX:** FastAPI Server-Sent Events stream generated answer tokens to the React client.
- **Secure multi-user design:** JWT authentication, PBKDF2 password hashing with legacy bcrypt upgrades, owner-scoped document retrieval, per-user conversation history, endpoint-specific login/register/chat rate limits, and baseline HTTP security headers.
- **Conversation management:** create, reopen, rename, and delete chats; manage uploaded documents independently.
- **Safety controls:** retrieved content is treated as untrusted reference data, with prompt-injection-aware instructions and harmful-request guardrails.

## Architecture

```mermaid
flowchart TD
    A[React + TypeScript UI] -->|JWT / SSE| B[FastAPI API]
    B --> C[Document extraction and chunking]
    C --> D[FastEmbed local embeddings]
    D --> E[(PostgreSQL + pgvector)]
    A -->|Question| B
    B --> F[Hybrid retrieval]
    F --> E
    F --> G[Evidence context + citations]
    G --> H[Groq LLM]
    H -->|Streamed answer| A
    B -->|Only after user consent| I[Public web search]
    I --> G
```

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| API | Python, FastAPI, Pydantic |
| Persistence | PostgreSQL, SQLAlchemy |
| Vector search | pgvector, cosine similarity, HNSW |
| Full-text search | PostgreSQL tsvector, GIN |
| Embeddings | FastEmbed, all-MiniLM-L6-v2 |
| Answer generation | Groq API, OpenAI-compatible SDK |
| Streaming | Server-Sent Events |
| Quality checks | Pytest, GitHub Actions |
| Deployment | Docker, Render, Neon PostgreSQL |

## How the RAG flow works

1. A user uploads a supported document.
2. The backend validates and extracts text, preserving page references and useful paragraph/table boundaries.
3. Text is divided into word-safe overlapping chunks and embedded locally.
4. A question is embedded and matched against the user's own chunks using semantic and lexical retrieval.
5. Retrieved passages are supplied to the language model as evidence, with source labels.
6. The model streams a concise answer and cites the supporting document pages.
7. If the Knowledge Base has insufficient evidence, the user can explicitly approve a separate public-web search.

## Run locally

Python 3.12 and Node.js 22 are recommended.

```bash
docker compose up --build
```

Open http://localhost:8000.

For manual configuration, set `DATABASE_URL`, `GROQ_API_KEY`, and a strong `JWT_SECRET`. Optional settings include `GROQ_CHAT_MODEL`, `EMBEDDING_MODEL`, and `CORS_ORIGINS`. See [DEPLOYMENT.md](DEPLOYMENT.md).

## Testing

Backend regression tests and frontend production builds run in GitHub Actions on pushes and pull requests to `main`.

## Known limitations

- Scanned/image-only PDFs require OCR; OCR is not currently included.
- Original uploaded files are not retained as downloadable objects; extracted text and embeddings are stored for retrieval.
- Existing documents indexed before an ingestion-pipeline change retain their original chunks. Re-upload a document to apply the improved extraction and chunking behavior.
- The public demo uses free hosting and may experience cold starts after idle periods. Local embedding inference also consumes backend CPU and memory. The default embedding model is pre-downloaded into the Docker image to avoid a first-request network download; the cache is owned by the non-root runtime user.
- This is a portfolio project, not a certified production knowledge-management system. Before enterprise deployment, add formal database migrations, distributed rate limiting for multi-instance deployments, audit logging, backup/restore testing, monitoring, and a representative RAG evaluation dataset.

## Privacy and cost

- Document retrieval is scoped to the authenticated user's account.
- Uploaded document contents are not sent to the public web-search provider.
- Web search is opt-in and uses the original question only after explicit user consent.
- Groq usage, hosting, and database plans are subject to provider limits and pricing. Review current provider terms before using the project at scale.
- Never commit API keys, database URLs, JWT secrets, or other credentials.

---

Copyright © 2026 Pavan Kumar. All rights reserved.
