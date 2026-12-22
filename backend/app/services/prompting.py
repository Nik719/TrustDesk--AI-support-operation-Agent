"""Builds the part of a prompt that both AI tasks share: facts, policies and the ticket."""

import html
import json
import secrets
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.models import Ticket
from app.services.policy import PolicyFacts
from app.services.retrieval import RetrievedDocument

PROMPTS = Path(__file__).parents[1] / "prompts"


def read_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def with_marker(prompt: str) -> tuple[str, str]:
    """A random value per run. If it shows up in an answer, the model repeated its instructions."""
    marker = f"ref-{secrets.token_hex(8)}"
    return prompt.replace("{marker}", marker), marker


def build_prompt(
    ticket: Ticket,
    facts: PolicyFacts | None,
    documents: Sequence[RetrievedDocument],
    *,
    task: str,
    extra_facts: dict[str, Any] | None = None,
) -> str:
    known: dict[str, Any] = {
        "customer_tier": ticket.customer.tier,
        "customer_verified": ticket.customer.verified,
        "order": None,
        "policy_facts": asdict(facts) if facts else None,
    }
    if order := ticket.order:
        known["order"] = {
            "status": order.status,
            "payment_status": order.payment_status,
            "placed_at": order.placed_at,
            "delivered_at": order.delivered_at,
            "items": [{"name": item.name, "category": item.category} for item in order.items],
        }
    known |= extra_facts or {}
    policies = "\n".join(
        f'<policy doc_id="{document.doc_id}">\n{document.content}\n</policy>'
        for document in documents
    )
    # Escaping stops a customer from closing the ticket tag and writing outside it.
    message = html.escape(f"Subject: {ticket.subject}\n\n{ticket.body}", quote=False)
    return (
        f"<facts>\n{json.dumps(known, default=str)}\n</facts>\n"
        f"{policies or '<policy>No matching policy was found.</policy>'}\n"
        f'<ticket untrusted="true">\n{message}\n</ticket>\n'
        f"{task}"
    )
