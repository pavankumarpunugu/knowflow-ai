import logging
from sqlalchemy import text
from sqlalchemy.orm import Session
from .ai import embed_texts

logger = logging.getLogger(__name__)


def retrieve(db: Session, owner_id: int, question: str, limit: int = 8):
    vector = embed_texts([question])[0]
    vector_literal = "[" + ",".join(str(value) for value in vector) + "]"
    # pgvector applies WHERE filters after approximate HNSW traversal. With
    # per-user filtering, the default scan can stop before enough of this
    # user's rows are found. Neon runs pgvector 0.8+, so iterative scans make
    # the ANN search continue until it finds enough qualifying candidates.
    db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    db.execute(text("SET LOCAL hnsw.ef_search = 100"))
    sql = text("""
      WITH semantic_candidates AS (
        SELECT c.id
        FROM chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE d.owner_id = :owner_id AND c.embedding IS NOT NULL
        ORDER BY c.embedding <=> CAST(:embedding AS vector)
        LIMIT 40
      ),
      lexical_candidates AS (
        SELECT c.id
        FROM chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE d.owner_id = :owner_id
          AND to_tsvector('english', c.content) @@ plainto_tsquery('english', :query)
        ORDER BY ts_rank_cd(to_tsvector('english', c.content), plainto_tsquery('english', :query)) DESC
        LIMIT 40
      ),
      candidate_ids AS (
        SELECT id FROM semantic_candidates
        UNION
        SELECT id FROM lexical_candidates
      ),
      candidates AS (
        SELECT c.id, c.content, c.page_number, d.id AS document_id, d.filename,
          (1 - (c.embedding <=> CAST(:embedding AS vector))) AS semantic_score,
          ts_rank_cd(to_tsvector('english', c.content), plainto_tsquery('english', :query)) AS lexical_score
        FROM candidate_ids ids
        JOIN chunks c ON c.id = ids.id
        JOIN documents d ON d.id = c.document_id
        WHERE d.owner_id = :owner_id
      )
      SELECT *, (0.65 * GREATEST(semantic_score, 0) + 0.35 * lexical_score) AS hybrid_score
      FROM candidates
      ORDER BY hybrid_score DESC
      LIMIT :limit
    """)
    rows = db.execute(
        sql,
        {"embedding": vector_literal, "query": question, "owner_id": owner_id, "limit": limit},
    ).mappings().all()
    accepted = [
        dict(row) for row in rows
        if float(row["semantic_score"] or 0) >= 0.38
        or float(row["lexical_score"] or 0) >= 0.08
    ]
    top_semantic = max((float(row["semantic_score"] or 0) for row in rows), default=0.0)
    top_lexical = max((float(row["lexical_score"] or 0) for row in rows), default=0.0)
    logger.info(
        "Knowledge Base retrieval candidates=%d accepted=%d top_semantic=%.3f top_lexical=%.3f",
        len(rows), len(accepted), top_semantic, top_lexical,
    )
    return accepted
