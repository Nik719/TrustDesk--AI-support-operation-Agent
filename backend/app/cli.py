"""Command line tools. Run from backend/ with: uv run python -m app.cli <command>"""

import argparse
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def init_env(root: Path = ROOT) -> None:
    """Create .env from .env.example with random secrets. Never overwrites."""
    target = root / ".env"
    if target.exists():
        raise SystemExit(f"{target} already exists. Nothing was changed.")
    content = (root / ".env.example").read_text(encoding="utf-8")
    database_password = secrets.token_hex(16)  # hex needs no escaping inside a URL
    values = {
        "POSTGRES_PASSWORD": database_password,
        "JWT_SECRET": secrets.token_hex(32),
        "DEMO_PASSWORD": secrets.token_urlsafe(9),
    }
    for name, value in values.items():
        content = re.sub(rf"^{name}=$", f"{name}={value}", content, flags=re.MULTILINE)
    content = content.replace("//trustdesk:@", f"//trustdesk:{database_password}@")
    with target.open("x", encoding="utf-8") as file:
        file.write(content)
    print(f"Created {target}. The demo password is DEMO_PASSWORD in that file.")


def seed() -> None:
    from app.config import DATA_DIR, get_settings
    from app.db import session_factory
    from app.services.loader import load_starter_pack

    with session_factory()() as session:
        password = get_settings().demo_password.get_secret_value()
        counts = load_starter_pack(session, DATA_DIR, password)
    for table, count in counts.items():
        print(f"{table:24}{count:>4}")


def llm_check() -> None:
    """Classify one invented message, to prove that the key and the model work."""
    from app.config import get_settings
    from app.llm.base import LLMError, generate_with_retry
    from app.llm.factory import get_llm
    from app.services.triage import SYSTEM_PROMPT, TriageOutput

    llm = get_llm()
    print(f"Provider: {get_settings().llm_provider}, model: {llm.model}")
    message = "<ticket>My new kettle leaks and I want to send it back.</ticket>"
    try:
        result = generate_with_retry(llm, system=SYSTEM_PROMPT, user=message, schema=TriageOutput)
    except LLMError as error:
        raise SystemExit(f"Failed: {error.code}. {error}") from None
    print(f"Tokens: {result.input_tokens} in, {result.output_tokens} out")
    print(result.value.model_dump_json(indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-env", help="create .env with random secrets")
    commands.add_parser("seed", help="load the starter pack and demo users")
    commands.add_parser("llm-check", help="send one test message to the configured model")
    match parser.parse_args().command:
        case "init-env":
            init_env()
        case "seed":
            seed()
        case "llm-check":
            llm_check()


if __name__ == "__main__":
    main()
