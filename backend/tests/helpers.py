from app.llm.base import LLMResult
from app.services.drafting import DraftOutput
from app.services.triage import TriageOutput


def answer(**changes):
    return TriageOutput(
        **{
            "category": "general",
            "priority": "low",
            "sentiment": "neutral",
            "should_escalate": False,
            "contains_suspicious_instructions": False,
            "reason_summary": "Because.",
        }
        | changes
    )


class ScriptedMock:
    """Does exactly what a test tells it to. A step is an answer, an error or a function."""

    provider, model = "scripted", "scripted-1"

    def __init__(self, *steps):
        self.steps, self.calls = list(steps), []

    def generate(self, *, system, user, schema):
        self.calls.append((system, user))
        step = self.steps.pop(0)
        step = step(system, user) if callable(step) else step
        if isinstance(step, Exception):
            raise step
        return LLMResult(step, 100, 20)


def draft_answer(**changes):
    return DraftOutput(
        **{
            "reply": "Hello, we can request a replacement for you.",
            "citations": ["KB-REFUND-001"],
            "suggested_actions": [],
            "enough_policy_evidence": True,
        }
        | changes
    )
