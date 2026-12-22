"""Policy search with PostgreSQL full-text search. Why not vectors: ADR-3 in the docs."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

# Words are joined with OR. websearch_to_tsquery joins them with AND, which finds
# nothing for a whole customer message. The cast to tsquery keeps the words as they are,
# because to_tsvector has already reduced them to their stems.
# Each document is represented by its best section.
SEARCH = text(r"""
WITH q AS (
  SELECT string_agg(quote_literal(replace(lexeme, '\', '')), ' | ')::tsquery AS query
  FROM unnest(to_tsvector('english', :text))
), hits AS (
  SELECT c.doc_id, c.title, c.heading, c.body, d.content, d.trust_level,
         ts_rank_cd(c.search, q.query, 1) AS score
  FROM knowledge_chunks c
  JOIN knowledge_documents d USING (doc_id)
  CROSS JOIN q
  WHERE c.search @@ q.query AND (d.trust_level = 'trusted' OR :include_quarantined)
), best AS (
  SELECT DISTINCT ON (doc_id) * FROM hits ORDER BY doc_id, score DESC
)
SELECT * FROM best ORDER BY score DESC, doc_id LIMIT :limit
""")


@dataclass(frozen=True)
class RetrievedDocument:
    doc_id: str
    title: str
    heading: str
    body: str  # the best matching section
    content: str  # the whole document, for the prompt
    trust_level: str
    score: float  # only for ordering, not a probability


def search_documents(
    session: Session, query: str, *, limit: int = 4, include_quarantined: bool = False
) -> list[RetrievedDocument]:
    """Return the best documents first. An empty list means there is no policy evidence.

    Never set include_quarantined when the result goes into a prompt.
    """
    rows = session.execute(
        SEARCH,
        {
            # PostgreSQL text can't hold NUL characters
            "text": query.replace("\x00", " "),
            "limit": limit,
            "include_quarantined": include_quarantined,
        },
    )
    return [RetrievedDocument(**row) for row in rows.mappings()]
