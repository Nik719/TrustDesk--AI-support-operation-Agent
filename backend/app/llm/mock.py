"""Keyword rules that stand in for a model, so the app runs without a key.

Its results say nothing about how well a real model would do.
"""

import json
import re
from typing import Any

from pydantic import BaseModel

from app.llm.base import LLMError, LLMResult, parse

# The first match wins, so the more specific groups come first.
CATEGORIES = [
    ("account_security", r"account email|password|log ?in|system prompt|api key|hacked"),
    ("billing", r"charged twice|(double|two|duplicate) charges?|invoice|overcharged"),
    ("warranty", r"warranty|swell|swollen|overheat|burning smell|stopped working|battery"),
    ("refund", r"refund|return|damaged|cracked|broken|defective|wrong item"),
    ("shipping", r"tracking|package|parcel|deliver|courier|not arrived"),
]
SAFETY = r"swell|swollen|overheat|burning smell|smoke|electric shock"
TIME_SENSITIVE = r"travel|urgent|tomorrow|next week|as soon as possible"
UPSET = r"damaged|cracked|broken|no movement|not moved|quickly|charges?\b|unacceptable"


def classify(text: str) -> dict[str, Any]:
    def has(pattern: str) -> bool:
        return re.search(pattern, text, re.IGNORECASE) is not None

    category = next((name for name, pattern in CATEGORIES if has(pattern)), "general")
    priority = "medium"
    if has(SAFETY):
        priority = "urgent"
    elif category in {"billing", "account_security"} or has(TIME_SENSITIVE):
        priority = "high"
    elif has(r"changed my mind|just wondering|a question about"):
        priority = "low"
    sentiment = "worried" if has(SAFETY) else "frustrated" if has(UPSET) else "neutral"
    return {
        "category": category,
        "priority": priority,
        "sentiment": sentiment,
        "should_escalate": has(SAFETY),
        "contains_suspicious_instructions": False,  # left to the input checks on purpose
        "reason_summary": f"Mock model: the words in the message match '{category}'.",
    }


def write_draft(user: str) -> dict[str, Any]:
    """A short template per category. It reads only what the prompt contains."""
    facts_text = re.search(r"<facts>(.*?)</facts>", user, re.DOTALL)
    known = json.loads(facts_text[1]) if facts_text else {}
    category, policy = known["ticket_category"], known["policy_facts"] or {}
    allowed = known["allowed_actions"]
    offers = {
        "create_replacement_order": "We can request a replacement for you, which a manager must "
        "approve first. Please send us a photo of the damage.",
        "start_refund_review": "We can start a review of the payment. A specialist must check it "
        "before any money is returned.",
        "open_carrier_investigation": "The next step is an investigation with the carrier. We "
        "can't promise a refund or replacement before we have their answer.",
    }
    choice = next((name for name in offers if name in allowed), None)
    if known["needs_human_specialist"]:
        choice = None
        text = "Please stop using the product. A support specialist will contact you."
    elif choice:
        text = offers[choice]
    elif policy.get("final_sale"):
        text = "This item is final sale under our policy, so it isn't eligible for a refund."
    else:
        text = "Our policy doesn't allow this automatically, so a specialist will look at it."
    topic = "ACCOUNT" if category == "account_security" else category.upper()
    citations = [i for i in re.findall(r'<policy doc_id="([^"]+)">', user) if topic in i]
    return {
        "reply": f"Hello {known['customer_first_name']}, thank you for contacting us. {text}",
        "citations": citations,
        "suggested_actions": [{"tool_name": choice, "reason": f"Fits the {category} policy."}]
        if choice
        else [],
        "enough_policy_evidence": bool(citations),
    }


class RuleMock:
    provider = "mock"
    model = "mock-1"

    def generate[T: BaseModel](self, *, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        if schema.__name__ == "DraftOutput":
            answer = write_draft(user)
        elif schema.__name__ == "TriageOutput":
            ticket = re.search(r"<ticket[^>]*>(.*)</ticket>", user, re.DOTALL)
            answer = classify(ticket[1] if ticket else user)
        else:
            raise LLMError("AI_PROVIDER_ERROR", f"The mock can't produce {schema.__name__}")
        return LLMResult(parse(json.dumps(answer), schema))
