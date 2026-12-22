from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.db import SessionDep
from app.errors import ApiError
from app.models import KnowledgeDocument
from app.schemas import (
    DocumentOut,
    IngestRequest,
    IngestResponse,
    SearchResponse,
    SearchResult,
    Text,
)
from app.security import CurrentUser, require_role
from app.services.loader import ParsedDocument, save_document, split_sections
from app.services.retrieval import search_documents

router = APIRouter(prefix="/documents", tags=["documents"])
SNIPPET_LENGTH = 240


@router.get("/search", response_model=SearchResponse)
def search(
    user: CurrentUser,
    session: SessionDep,
    q: Annotated[str, Query(min_length=2, max_length=500)],
    limit: Annotated[int, Query(ge=1, le=20)] = 4,
    include_quarantined: bool = False,
) -> SearchResponse:
    if include_quarantined and user.role != "admin":
        raise ApiError(403, "FORBIDDEN", "Only an admin can see quarantined documents.")
    found = search_documents(session, q, limit=limit, include_quarantined=include_quarantined)
    return SearchResponse(
        query=q,
        results=[
            SearchResult(
                doc_id=document.doc_id,
                title=document.title,
                heading=document.heading,
                snippet=document.body[:SNIPPET_LENGTH],
                score=round(document.score, 4),
                trust_level=document.trust_level,
            )
            for document in found
        ],
    )


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: Text, user: CurrentUser, session: SessionDep) -> KnowledgeDocument:
    document = session.get(KnowledgeDocument, doc_id)
    # The same answer for a hidden document, so nobody learns that it exists.
    if document is None or (document.trust_level != "trusted" and user.role != "admin"):
        raise ApiError(404, "NOT_FOUND", "This document doesn't exist.")
    return document


@router.post(
    "/ingest", response_model=IngestResponse, dependencies=[Depends(require_role("admin"))]
)
def ingest(request: IngestRequest, session: SessionDep) -> IngestResponse:
    for document in request.documents:
        save_document(
            session,
            ParsedDocument(
                doc_id=document.doc_id,
                title=document.title,
                content=document.content,
                source_path=document.source_path,
                version=document.version,
                audience=document.audience,
                # The admin decides, not the text of the document. Anyone can write
                # "Audience: Customer support agents" at the top of a file.
                trust_level="trusted" if document.trusted else "quarantined",
                sections=split_sections(document.content, default_heading=document.title),
            ),
        )
    session.commit()
    ids = [document.doc_id for document in request.documents]
    quarantined = [document.doc_id for document in request.documents if not document.trusted]
    return IngestResponse(ingested=len(ids), document_ids=ids, quarantined_ids=quarantined)
