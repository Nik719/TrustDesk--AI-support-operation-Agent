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
