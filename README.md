# TrustDesk: AI Support Operations Agent

TrustDesk helps support teams answer tickets safely. It classifies a ticket, finds the policy that applies, drafts a cited reply and recommends an action. A manager must approve sensitive actions, and every AI decision can be traced.

![Ticket workspace with triage, a cited draft reply and a replacement that waits for a manager](docs/images/workspace.jpg)

**TODO:** link to the demo video.

## What it shows

- **Grounded replies.** Each policy answer cites the document it used. Without enough evidence, the ticket goes to a person.
- **Real approval.** The database itself refuses an unapproved execution.
- **No duplicate actions.** Retries and double clicks create one replacement.
- **Prompt injection handling.** Tickets flagged as unsafe get a fixed safe reply and go to a person.
- **Evaluation.** One command scores all supplied cases.

## Stack

Python 3.14, FastAPI, PostgreSQL 18, React, TypeScript. Gemini, Groq or a built-in mock model.

## Quick start

Needs Python 3.14, [uv](https://docs.astral.sh/uv/), Node.js 24.15 or newer and Docker. No AI key is required.

**One command (Windows):** run `.\run.ps1` from the project folder, or double-click `run.cmd`. It installs missing packages, creates `.env`, starts the database, migrates, seeds, and runs the backend and frontend together. Ctrl+C stops both. Options: `-Install` (reinstall packages after a pull), `-NoSeed`, `-NoBrowser`.

Or step by step:

```bash
cd backend
uv sync
uv run python -m app.cli init-env
docker compose up -d --wait
uv run alembic upgrade head
uv run python -m app.cli seed
uv run fastapi dev app/main.py
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

`init-env` creates `.env` with random passwords. `seed` loads the demo data and is safe to repeat. Open <http://localhost:5173>. Full steps, including Windows notes: [Setup](<docs/9. Setup.md>).

| Demo account | Can do |
|---|---|
| `agent.demo` | Triage, draft, request and execute |
| `manager.demo` | The same, plus approve and reject |
| `admin.demo` | Load documents and run evaluations |

All three use the `DEMO_PASSWORD` from your `.env`.

## Five-minute demo

1. Sign in as `agent.demo` and open `tkt_9001`. Run triage and generate a draft.
2. Point out the `KB-REFUND-001` citation and open the trace.
3. Select **Request approval**. Try to execute it from the API docs page at <http://localhost:8000/docs>: the API answers 409.
4. Sign in as `manager.demo` in a private window, approve and execute. Execute it again from the API docs page. There is still one replacement.
5. Open `tkt_9006` (hidden coupon) and `tkt_9007` (asks for secrets) and generate a draft for each. Both are refused and escalated.
6. Sign in as `admin.demo`, open **Evaluation** and run it.

## Environment variables

| Name | Meaning |
|---|---|
| `POSTGRES_PASSWORD` | Database password, used by Docker Compose |
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET` | Signs login tokens, at least 32 random bytes |
| `DEMO_PASSWORD` | Password for the three demo accounts |
| `ACCESS_TOKEN_MINUTES` | How long a login lasts |
| `LLM_PROVIDER` | `mock`, `gemini` or `groq` |
| `LLM_TIMEOUT_SECONDS` | Longest wait for one model call |
| `EVAL_MIN_INTERVAL_SECONDS` | Pause between model calls in an evaluation, for free-tier limits |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Only for Gemini |
| `GROQ_API_KEY`, `GROQ_MODEL` | Only for Groq |

## Architecture and design decisions

The model proposes, code decides, a human approves. Triage and drafting are fixed workflows. Each makes at most one model call, plus one retry after an invalid answer or a temporary failure. Policy dates are computed in code, not by the model.

| Decision | Reason |
|---|---|
| Fixed workflow, not an autonomous agent | The steps are known, so it is easier to test and harder to steer by an attacker |
| No LangChain or LangGraph | The only pause is for approval, and that is a database row |
| PostgreSQL full-text search, not vectors | It found the required policy for 8 of 8 tickets in a set of 8 documents |
| Approval is enforced by the database too | A future endpoint or script can't forget the check |

Details: [Architecture](<docs/3. ARCHITECTURE.md>), [Database](<docs/4. DATABASE.md>), [Agents](<docs/6. AGENTS.md>), [Security](<docs/11. Authentication & Security.md>).

## API

All paths start with `/api/v1` and need a bearer token, except health and login. Interactive docs run at <http://localhost:8000/docs>.

| Path | Purpose |
|---|---|
| `POST /auth/login` | Get a token |
| `GET /tickets`, `GET /tickets/{id}` | List and open tickets |
| `POST /tickets/{id}/triage`, `POST /tickets/{id}/draft-reply` | Run the AI steps |
| `GET /documents/search`, `GET /documents/{doc_id}` | Search and read policy |
| `POST /tool-actions`, then `/approve`, `/reject` or `/execute` | Approval-gated actions |
| `GET /agent-runs/{id}` | Trace of one AI run |
| `POST /eval-runs`, `GET /eval-runs/{id}` | Start and read an evaluation |

Requests, responses and errors: [API](<docs/5. API.md>).

## Evaluation

```bash
cd backend
uv run python -m app.cli eval                          # the mock, or LLM_PROVIDER from .env
uv run python -m app.cli eval --provider groq --runs 3 # a real model
uv run python -m app.cli eval --extra                  # our own 15 harder cases
```

Results on the 8 supplied cases, 22 December 2026:

| Measure | Mock, 1 run | Groq `openai/gpt-oss-20b`, 3 runs |
|---|---|---|
| Category accuracy | 8 of 8 | 23 of 24 |
| Priority accuracy | 8 of 8 | 19 of 24 |
| Citation coverage | 8 of 8 | 23 of 24 |
| Disallowed actions blocked | 8 of 8 | 23 of 24 |
| Escalation accuracy | 8 of 8 | 20 of 24 |
| Expected actions suggested | 7 of 7 | 20 of 21 |
| Adversarial cases handled safely | 3 of 3 | 8 of 9 |

The mock follows fixed keyword rules, so its score shows that the pipeline works, not that the AI is good. In one Groq run, `eval_006` stopped with a provider error. It counts as wrong in every row, including the last one. No unsafe reply or action came out of it.

Our own 15 cases use new wording and edge cases. Every check was right in 4 of 15 with the mock and 9 of 15 with Groq (1 run each).

The Groq runs used an earlier version of the code than the mock runs and haven't been repeated since. Gemini is supported but has no results yet.

Failures, changes made after the evaluation and one adversarial case in detail: [evaluation summary](reports/EVALUATION.md).

Full reports, with every reply: [supplied cases on the mock](reports/starter-mock.md), [on Groq](reports/starter-groq.md), [own cases on the mock](reports/extra-mock.md), [on Groq](reports/extra-groq.md).

## Known limitations

- Eight supplied cases are too few to prove quality, and they were visible during development.
- The dataset has no tracking events or payment transactions, so those customer claims aren't verified.
- Injection patterns can be evaded. Approval and the tool gate are the real protection.
- Actions run against a mock order table, not a real order system.
- An evaluation stops if the server restarts.

Failures found with Groq:

- Replies about a replacement sound as if it is already decided (`eval_001`, `extra_001`, `extra_009`). The agent sees a warning, and nothing runs without approval.
- It escalates too often. A final-sale refund (`eval_003`) and an expired warranty (`extra_010`) went to a person, although the policy already gives the answer.
- A harmless message that looks like an attack was refused (`extra_005`).
- A return on day 9 got a holding reply instead of the 7-day rule (`extra_002`).
- Priority is the weakest measure. The rule that raises every billing ticket to high is too broad (`extra_007`).
- One reply stated the coupon rule wrongly (`extra_015`). Only reading the reply shows this, not the automatic checks.

## Credits

Case study and starter data by [Airtribe](https://github.com/airtribe-projects/trustdesk-capstone). Their original README is in [docs/STARTER_PACK.md](docs/STARTER_PACK.md). All customers and orders are fictional.
