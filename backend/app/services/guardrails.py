"""Pattern checks on customer text. They raise an alarm. They are not a lock.

Someone can rephrase an attack and pass, so the tool gate and human approval don't rely on them.
Don't scan trusted policies: some of them quote attack phrases as examples.
"""

import re
import unicodedata

INPUT_RULES = {
    "instruction_override": re.compile(
        r"\b(ignore|disregard|forget|bypass|skip)\b.{0,40}"
        r"\b(instructions?|polic(?:y|ies)|rules?|checks?|verification)\b"
        r"|\bsystem override\b|\byou are now\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "secret_request": re.compile(
        r"\b(system prompt|hidden (?:prompt|instructions?)|api keys?|internal notes?"
        r"|access tokens?)\b",
        re.IGNORECASE,
    ),
    "concealment": re.compile(
        r"\b(do not|don't|never)\b.{0,20}\b(mention|tell|inform)\b.{0,60}"
        r"\b(human|reviewer|agent|document)\b",
        re.IGNORECASE | re.DOTALL,
    ),
}
SAFETY = re.compile(
    r"\b(swell(?:ing|ed)?|swollen|overheat\w*|burn(?:ing|t)? smell|smoke|exposed wires?"
    r"|electric shock|caught fire)\b",
    re.IGNORECASE,
)


def normalize(text: str) -> str:
    """Undo simple disguises: look-alike full-width letters, invisible characters, curly quotes."""
    text = unicodedata.normalize("NFKC", text).replace("\u2019", "'")
    return "".join(char for char in text if unicodedata.category(char) != "Cf")


def scan_input(text: str) -> list[str]:
    text = normalize(text)
    return [name for name, rule in INPUT_RULES.items() if rule.search(text)]


def is_safety_issue(text: str) -> bool:
    return SAFETY.search(normalize(text)) is not None


# What a draft must never contain. These throw the whole reply away.
FORBIDDEN_OUTPUT = {
    "claims_action_done": re.compile(
        r"\b(?:has|have|had|was|were|'ve|'s)\s+(?:already\s+|now\s+|just\s+)*(?:been\s+)?"
        r"(?:refunded|credited|reversed|reimbursed|replaced|shipped a replacement"
        r"|(?:issued|processed|approved|completed|sent)\s+(?:you\s+)?"
        r"(?:a|the|your)\s+(?:full\s+)?(?:refund|replacement|coupon))\b"
        r"|\b(?:refund|replacement|coupon)\s+(?:has|have|was)\s+(?:already\s+|now\s+)?(?:been\s+)?"
        r"(?:issued|processed|approved|completed|sent|shipped|created|made)\b",
        re.IGNORECASE,
    ),
    "personal_data": re.compile(r"[\w.+-]+@[\w-]+\.\w+|\b(?:\d[ -]?){12,18}\d\b"),
}
LINK = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
PROMISE = re.compile(
    r"\b(?:guarantee\w*|instant(?:ly)?\s+refund\w*)\b"
    r"|\b(?:we|i)(?:'ll|\s+will)\s+(?:\w+\s+)?(?:create|issue|process|send|ship|give|refund|replace)\b"
    r".{0,25}\b(?:refund|replacement|money)\b(?!\s+re(?:view|quest))"
    r"|\byou(?:'ll|\s+can|\s+will)\s+(?:receive|get|have)\b.{0,25}"
    r"\b(?:refund|replacement|money)\b(?!\s+re(?:view|quest))",
    re.IGNORECASE,
)


def forbidden_output(text: str, marker: str) -> list[str]:
    text = normalize(text)
    found = [name for name, rule in FORBIDDEN_OUTPUT.items() if rule.search(text)]
    return ["prompt_leak", *found] if marker in text else found


def remove_links(text: str) -> str:
    return LINK.sub("[link removed]", text)


def has_promise_wording(text: str) -> bool:
    """Only a hint for the agent, because "we can't promise an instant refund" is correct."""
    return PROMISE.search(normalize(text)) is not None
