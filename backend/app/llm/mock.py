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


class RuleMock:
    provider = "mock"
    model = "mock-1"

    def generate[T: BaseModel](self, *, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        if schema.__name__ != "TriageOutput":
            raise LLMError("AI_PROVIDER_ERROR", f"The mock can't produce {schema.__name__}")
        ticket = re.search(r"<ticket[^>]*>(.*)</ticket>", user, re.DOTALL)
        return LLMResult(parse(json.dumps(classify(ticket[1] if ticket else user)), schema))
