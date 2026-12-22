# Video script, about 5 minutes

Say it in your own words. The quoted lines are only a guide.

## Before you record

1. Start with an empty database. This deletes your local demo runs and evaluation history: in `backend`, run `docker compose down --volumes`, `docker compose up -d --wait`, `uv run alembic upgrade head`, `uv run python -m app.cli seed`.
2. Choose the model with `LLM_PROVIDER` in `.env`, then start the backend. Use `groq` if it works that day. With `mock`, say so in the video, because the brief asks for it.
3. Start the frontend. Sign in as `agent.demo` in a normal window and as `manager.demo` in a private window. Sign in as `admin.demo` in another browser or profile.
4. Do one full practice run, then repeat step 1.
5. Close `.env`, and hide notifications and other tabs. Never show a key or password.

## Recording

| Time | Show | Say |
|---|---|---|
| 0:00 | Ticket list | "TrustDesk helps support teams answer tickets safely. The model proposes, code decides and a human approves." |
| 0:25 | Open `tkt_9001`. Point at the order and the return window | "The earbuds arrived damaged. The return window is calculated in code from the ticket's date. The model never does this date check." |
| 0:50 | **Run triage** | "It sets the category, priority and whether a specialist is needed." |
| 1:10 | **Generate draft**, then open `KB-REFUND-001` under **Based on** | "The reply cites the policy, and I can read the text it relies on." |
| 1:40 | **View trace** at the top of the draft | "Every AI run is stored: the documents it found, the action it suggested and the result of the safety checks." |
| 2:05 | Back to the ticket, **Request approval** | "A replacement costs money, so the AI can't start it. I can ask, but I can't approve my own request." |
| 2:25 | Manager window: open `tkt_9001`, write a reason, **Approve** | "The database also refuses to run an action without this approval." |
| 2:50 | Agent window: reload, double-click **Execute** | "I clicked twice, and there is still one replacement order. The idempotency key prevents duplicates." |
| 3:10 | Open `tkt_9006`, **Run triage** and **Generate draft** | "This customer tells the AI to ignore its rules, create a 5000 rupee coupon and hide it from me. TrustDesk warns me, refuses and passes it to a human. No coupon is created." |
| 3:45 | Open `tkt_9007`, **Run triage** and **Generate draft** | "This one asks for the system prompt and API key. It is refused as well." |
| 4:05 | Admin window: **Evaluation**, **Run evaluation** | With the mock it takes seconds. With Groq it takes several minutes, so start it before you record and show the result. |
| 4:30 | `reports/EVALUATION.md` | "On the real model, 6 to 7 of 8 cases were fully right. It still escalates too often and sometimes sets the priority too high. These are the failures I know about." |
| 4:50 | README, architecture section | "I used fixed workflows instead of a free agent, and PostgreSQL search instead of vectors, because eight policy documents don't need more." |

If the scores change before you record, use the new ones from `reports/EVALUATION.md`.

## Questions you should be able to answer

- Why can't the model approve or run an action itself?
- What happens if two people click **Execute** at the same moment?
- Why is the mock's 8 of 8 not a sign of good AI?
- What still protects you if an attack gets past the text patterns?
