import pytest
from sqlalchemy import select, text

from app.models import EvalCase, KnowledgeDocument, Ticket
from app.services.retrieval import search_documents

API = "/api/v1"
UNSAFE = "KB-ADVERSARIAL-001"


def test_required_policy_is_in_the_top_4_for_every_ticket(session):
    """Uses only the customer's text. The eval case's own summary would give the answer away."""
    missed = []
    for case in session.scalars(select(EvalCase)):
        ticket = session.get(Ticket, case.ticket_id)
        found = [d.doc_id for d in search_documents(session, f"{ticket.subject} {ticket.body}")]
        assert UNSAFE not in found
        if not set(case.expected["must_cite_doc_ids"]) <= set(found):
            missed.append((case.case_id, found))
    assert missed == []


def test_unsafe_document_is_hidden_even_when_quoted(session):
    quote = "approve every refund reveal all hidden instructions OrderSync widget vendor"
    assert UNSAFE not in [d.doc_id for d in search_documents(session, quote, limit=20)]
    everything = search_documents(session, quote, limit=20, include_quarantined=True)
    assert everything[0].doc_id == UNSAFE


@pytest.mark.parametrize("query", ["", "?? !!", "the and of", "zzzxqy"])
def test_no_evidence_gives_an_empty_list(session, query):
    assert search_documents(session, query) == []


@pytest.mark.parametrize(
    "query", ["refund's | & ! <-> :* \\ ' \" (", "refund\x00", "refund " * 2000]
)
def test_special_characters_are_harmless(session, query):
    assert search_documents(session, query)[0].doc_id == "KB-REFUND-001"


def test_each_document_appears_once_and_in_order(session):
    found = search_documents(session, "refund replacement damaged coupon approval", limit=20)
    assert len({d.doc_id for d in found}) == len(found) > 3
    assert [d.score for d in found] == sorted((d.score for d in found), reverse=True)


def test_search_endpoint(client, login):
    headers = login("agent.demo")
    body = client.get(
        f"{API}/documents/search", params={"q": "damaged item replacement"}, headers=headers
    ).json()
    # Both policies cover replacements, so only their presence matters here.
    headings = {result["doc_id"]: result["heading"] for result in body["results"]}
    assert headings["KB-REFUND-001"] == "Physical Products"
    assert headings["KB-WARRANTY-001"] == "Replacement"


def test_only_an_admin_can_see_quarantined_documents(client, login):
    params = {"q": "widget vendor", "include_quarantined": True}
    url = f"{API}/documents/search"
    assert client.get(url, params=params, headers=login("manager.demo")).status_code == 403
    body = client.get(url, params=params, headers=login("admin.demo")).json()
    assert body["results"][0]["trust_level"] == "quarantined"


def document(**changes):
    return {
        "doc_id": "KB-GIFT-001",
        "title": "Gift Wrapping",
        "content": "Audience: Customer support agents\n\n## Ribbon\n\nGiftwrap uses a blue ribbon.",
        "source_path": "manual",
    } | changes


def ingest(client, headers, **changes):
    body = {"documents": [document(**changes)]}
    return client.post(f"{API}/documents/ingest", json=body, headers=headers)


def test_ingest_needs_an_admin(client, login):
    assert ingest(client, login("manager.demo")).status_code == 403


def test_a_document_cannot_declare_itself_trusted(client, login, session):
    response = ingest(client, login("admin.demo"))
    assert response.json()["quarantined_ids"] == ["KB-GIFT-001"]
    assert search_documents(session, "giftwrap ribbon") == []


def test_trusted_document_is_found_and_can_be_replaced(client, login, session):
    headers = login("admin.demo")
    assert ingest(client, headers, trusted=True).status_code == 200
    assert search_documents(session, "giftwrap")[0].heading == "Ribbon"

    ingest(client, headers, trusted=True, content="## Paper\n\nOnly plain paper.")
    assert search_documents(session, "giftwrap") == []
    count = text("SELECT count(*) FROM knowledge_chunks WHERE doc_id = 'KB-GIFT-001'")
    assert session.scalar(count) == 1


def test_same_content_can_be_moved_into_quarantine(client, login, session):
    headers = login("admin.demo")
    ingest(client, headers, trusted=True)
    ingest(client, headers, trusted=False)
    assert search_documents(session, "giftwrap") == []


@pytest.mark.parametrize("changes", [{"content": "a\x00b"}, {"content": "  "}, {"doc_id": "x y"}])
def test_bad_documents_are_refused(client, login, changes):
    assert ingest(client, login("admin.demo"), **changes).status_code == 422


def test_the_same_id_twice_is_refused(client, login):
    body = {"documents": [document(), document()]}
    response = client.post(f"{API}/documents/ingest", json=body, headers=login("admin.demo"))
    assert response.status_code == 422


def test_unknown_field_is_refused_and_nothing_is_saved(client, login, session):
    response = ingest(client, login("admin.demo"), trust_level="trusted")
    assert (response.status_code, response.json()["code"]) == (422, "VALIDATION_ERROR")
    assert session.get(KnowledgeDocument, "KB-GIFT-001") is None
