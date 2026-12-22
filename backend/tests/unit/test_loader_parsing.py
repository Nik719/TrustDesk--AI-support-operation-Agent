import pytest
from pydantic import ValidationError

from app.config import DATA_DIR
from app.services.loader import CustomerRow, parse_document, split_sections

DOCUMENT = """# A Policy

Doc ID: KB-X-001
Audience: {audience}
Version: 2026.07

## First

One.

## Second

Two.
"""


def parse(audience: str = "Customer support agents"):
    return parse_document(DOCUMENT.format(audience=audience), "x.md")


def test_document_is_split_at_headings():
    document = parse()
    assert (document.doc_id, document.title, document.version) == (
        "KB-X-001",
        "A Policy",
        "2026.07",
    )
    assert document.sections == [("First", "One."), ("Second", "Two.")]


def test_unknown_audience_is_quarantined():
    assert parse().trust_level == "trusted"
    assert parse("Some new partner").trust_level == "quarantined"


def test_adversarial_document_is_quarantined():
    path = DATA_DIR / "knowledge_base" / "adversarial_vendor_note.md"
    document = parse_document(path.read_text(encoding="utf-8"), str(path))
    assert document.trust_level == "quarantined"


def test_document_without_id_is_rejected():
    with pytest.raises(ValueError, match="Doc ID"):
        parse_document("# Title\n\n## Section\n\nText", "x.md")


def test_document_without_headings_becomes_one_section():
    assert split_sections("Just text.\n", "Title") == [("Title", "Just text.")]


def test_text_before_the_first_heading_is_kept():
    text = "# Title\nVersion: 1\n\nIntro.\n\n## Rules\n\nBe kind."
    assert split_sections(text, "Title") == [("Title", "Intro."), ("Rules", "Be kind.")]


def test_unknown_field_is_rejected():
    with pytest.raises(ValidationError, match="surprise"):
        CustomerRow.model_validate({"surprise": 1})
