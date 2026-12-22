from app.config import ROOT

FORBIDDEN = (
    "eval_cases",
    "EvalCase",
    "EvalTicketLabel",
    "ticket_labels",
    "expected_",
    "eval_00",
    "tkt_9",
)


def test_pipeline_never_mentions_eval_data():
    app = ROOT / "backend" / "app"
    files = [f for f in (app / "services").glob("*.py") if f.name not in {"loader.py", "evals.py"}]
    files += [*(app / "llm").glob("*.py"), *(app / "prompts").glob("*.md")]
    assert len(files) >= 9
    for file in files:
        text = file.read_text(encoding="utf-8")
        for word in FORBIDDEN:
            assert word not in text, f"{word!r} found in {file.name}"
