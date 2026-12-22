from sqlalchemy import text
from sqlalchemy.orm import Session
from .ai import embed_texts

def retrieve(db: Session, owner_id: int, question: str, limit: int = 6):
    vector = embed_texts([question])[0]
    vector_literal = "[" + ",".join(str(value) for value in vector) + "]"
    sql = text("""
      WITH candidates AS (
        SELECT c.id, c.content, c.page_number, d.id AS document_id, d.filename,
          (1 - (c.embedding <=> CAST(:embedding AS vector))) AS semantic_score,
          ts_rank_cd(to_tsvector('english', c.content), plainto_tsquery('english', :query)) AS lexical_score
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE d.owner_id = :owner_id AND c.embedding IS NOT NULL
      )
      SELECT *, (0.65 * GREATEST(semantic_score, 0) + 0.35 * lexical_score) AS hybrid_score
      FROM candidates ORDER BY hybrid_score DESC LIMIT :limit
    """)
    rows = db.execute(sql, {"embedding":vector_literal,"query":question,"owner_id":owner_id,"limit":limit}).mappings().all()
    # Do not pass arbitrary nearest-neighbour chunks to the model as evidence.
    # Keep only candidates with meaningful semantic or lexical relevance.
    return [
        dict(row) for row in rows
        if float(row["semantic_score"] or 0) >= 0.42
        or float(row["lexical_score"] or 0) >= 0.10
    ]
