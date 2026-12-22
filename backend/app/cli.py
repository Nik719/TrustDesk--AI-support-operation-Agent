"""Command line tools. Run from backend/ with: uv run python -m app.cli <command>"""

import argparse
import os
import re
import secrets
import subprocess
from datetime import UTC, datetime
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


def evaluation_database(name_suffix: str = "_eval") -> str:
    """Create an empty database for our own cases, so they never appear in the app."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import make_url, text

    from app.config import get_settings
    from app.db import make_engine

    url = make_url(get_settings().database_url)
    target = url.set(database=f"{url.database}{name_suffix}")
    admin = make_engine(url.render_as_string(hide_password=False))
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{target.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{target.database}"'))
    admin.dispose()
    config = Config(ROOT / "backend" / "alembic.ini")
    config.attributes["database_url"] = target.render_as_string(hide_password=False)
    command.upgrade(config, "head")
    return target.render_as_string(hide_password=False)


def code_version() -> str:
    command = ["git", "describe", "--always", "--dirty"]
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)  # noqa: S603
    except OSError, subprocess.CalledProcessError:
        return "unknown (no Git commit yet)"
    return result.stdout.strip()


def evaluate(
    *, extra: bool, provider: str | None, runs: int, cases: list[str] | None, report: Path
) -> None:
    if provider:
        os.environ["LLM_PROVIDER"] = provider  # must be set before the settings are read
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload, sessionmaker

    from app.config import DATA_DIR, get_settings
    from app.db import make_engine, session_factory
    from app.errors import ApiError
    from app.llm.factory import get_llm
    from app.models import EvalCase, EvalRun
    from app.services.eval_report import build_report
    from app.services.evals import PacedClient, create_run, execute_run
    from app.services.loader import load_extra_cases, load_starter_pack

    settings, llm = get_settings(), get_llm()
    sessions = session_factory()
    if extra:
        sessions = sessionmaker(make_engine(evaluation_database()), expire_on_commit=False)
        with sessions() as session:
            load_starter_pack(session, DATA_DIR, settings.demo_password.get_secret_value())
            load_extra_cases(session, ROOT / "backend" / "tests" / "evals")
            wanted = select(EvalCase.case_id).where(EvalCase.case_id.startswith("extra_"))
            cases = cases or sorted(session.scalars(wanted))

    client = PacedClient(llm, 0 if llm.provider == "mock" else settings.eval_min_interval_seconds)
    run_ids = []
    for number in range(1, runs + 1):
        with sessions() as session:
            try:
                run_id, chosen = create_run(session, client, case_ids=cases, user_id=None)
            except ApiError as error:
                raise SystemExit(f"{error.code}: {error.detail}") from None
        print(f"Run {number} of {runs}: {len(chosen)} cases on {llm.provider}, {llm.model}")
        execute_run(sessions, client, run_id, chosen, None)
        run_ids.append(run_id)

    with sessions() as session:
        query = select(EvalRun).where(EvalRun.eval_run_id.in_(run_ids))
        finished = list(
            session.scalars(
                query.options(selectinload(EvalRun.results)).order_by(EvalRun.started_at)
            )
        )
        by_id = {case.case_id: case for case in session.scalars(select(EvalCase))}
        title = "Evaluation: our own cases" if extra else "Evaluation: the starter cases"
        text = build_report(title, finished, by_id, code_version(), datetime.now(UTC))
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(text, encoding="utf-8")
    for run in finished:
        totals = "  ".join(
            f"{k} {v['passed']}/{v['total']}" for k, v in (run.metrics or {}).items()
        )
        print(f"{run.status}: {totals}")
    print(f"Report: {report.resolve()}")
    if any(run.status != "completed" for run in finished):
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-env", help="create .env with random secrets")
    commands.add_parser("seed", help="load the starter pack and demo users")
    commands.add_parser("llm-check", help="send one test message to the configured model")
    evaluation = commands.add_parser("eval", help="run the test cases and write a report")
    evaluation.add_argument("--extra", action="store_true", help="use our own cases instead")
    evaluation.add_argument("--provider", choices=["mock", "gemini", "groq"])
    evaluation.add_argument("--runs", type=int, choices=range(1, 6), default=1)
    evaluation.add_argument("--cases", nargs="+", metavar="CASE_ID")
    evaluation.add_argument("--report", type=Path, default=ROOT / "reports" / "eval.md")
    arguments = parser.parse_args()
    match arguments.command:
        case "init-env":
            init_env()
        case "seed":
            seed()
        case "llm-check":
            llm_check()
        case "eval":
            evaluate(
                extra=arguments.extra,
                provider=arguments.provider,
                runs=arguments.runs,
                cases=arguments.cases,
                report=arguments.report,
            )


if __name__ == "__main__":
    main()
