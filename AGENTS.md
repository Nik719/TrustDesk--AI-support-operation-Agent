# TrustDesk

AI support operations agent. FastAPI and PostgreSQL in `backend/`, React and TypeScript in `frontend/`.
Read `docs/3. ARCHITECTURE.md` before changing structure. Scope: `docs/1. PRD.md`.

## Commands
- Backend, from `backend/`: `uv run fastapi dev app/main.py`, `uv run pytest`, `uv run ruff check .`, `uv run mypy app`
- Frontend, from `frontend/`: `npm run dev`, `npm test`, `npm run build`
- Evaluation, from `backend/`: `uv run python -m app.cli eval`

## Rules that must not be broken
1. Never read `eval.*` tables, `expected_*` fields or `data/eval_cases.jsonl` from triage, drafting, retrieval or prompts.
2. Never put a ticket ID, eval case ID or test phrase in a prompt or rule.
3. Never use today's date for a policy window. Use the ticket's `created_at`.
4. Never execute a tool from model output. Request, approve and execute stay separate.
5. Never hold a database connection during a model call.
6. Never edit files in `data/`. Add new cases in new files.
7. Never print or commit secrets.

## Style
- Python: type hints everywhere, business rules in `services/`, no SDK calls outside `llm/`.
- TypeScript: no `any`, no `dangerouslySetInnerHTML`.
- Every change to a guardrail, gate or action needs a test that fails without it.

## Working with the owner
Explain why before writing large pieces of code. The owner is learning AI engineering: propose the design, let them write the core logic, then review it.
