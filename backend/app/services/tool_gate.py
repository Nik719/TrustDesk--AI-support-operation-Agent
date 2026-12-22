"""Decides in code which actions the AI may suggest. It never trusts the model's opinion."""

from app.models import ToolCatalogEntry
from app.services.policy import PolicyFacts


def gate(
    tool: ToolCatalogEntry | None,
    *,
    category: str,
    escalated: bool,
    facts: PolicyFacts | None,
) -> str | None:
    """Return None if the tool is allowed, or the reason why it is blocked."""
    if tool is None:
        return "unknown_tool"
    if not tool.ai_can_recommend:
        return "not_enabled_for_ai"
    if category not in tool.allowed_categories:
        return "category_not_allowed"
    if tool.tool_name == "escalate_to_human":
        return None
    if escalated:
        return "escalated_ticket"
    if facts is None:
        return "no_order"

    if tool.tool_name == "open_carrier_investigation" and not facts.investigation_possible:
        return "too_early"

    # A customer who was charged twice gets a review for any product. The return rules
    # below are about giving an item back, so they don't apply to billing.
    if tool.tool_name == "start_refund_review" and category == "billing":
        return None
    if tool.tool_name in {"create_replacement_order", "start_refund_review"}:
        if facts.final_sale:
            return "final_sale"
        in_policy = facts.warranty_active if category == "warranty" else facts.return_window_open
        if not in_policy:
            return "outside_policy_window"
    return None
