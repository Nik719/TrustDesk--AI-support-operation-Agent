"""Initial schema, as documented in docs/4. DATABASE.md

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = """
CREATE SCHEMA eval;

-- ---------- people ----------
CREATE TABLE users (
  user_id        text PRIMARY KEY,
  username       text NOT NULL UNIQUE,
  password_hash  text NOT NULL,
  role           text NOT NULL CHECK (role IN ('support_agent','support_manager','admin')),
  is_active      boolean NOT NULL DEFAULT true,
  created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE customers (
  customer_id text PRIMARY KEY,
  name        text NOT NULL,
  email       text NOT NULL,
  tier        text NOT NULL CHECK (tier IN ('standard','silver','gold')),
  country     text NOT NULL,
  created_at  date NOT NULL,
  verified    boolean NOT NULL,
  tags        text[] NOT NULL DEFAULT '{}'
);

-- ---------- orders ----------
CREATE TABLE orders (
  order_id              text PRIMARY KEY,
  customer_id           text NOT NULL REFERENCES customers,
  status                text NOT NULL,
  placed_at             date NOT NULL,
  delivered_at          date,
  eligible_return_until date,
  total                 numeric(12,2) NOT NULL CHECK (total >= 0),
  currency              text NOT NULL,
  payment_status        text NOT NULL,
  tracking_number       text,
  UNIQUE (order_id, customer_id)          -- target of the composite FK on tickets
);

CREATE TABLE order_items (
  order_id   text NOT NULL REFERENCES orders ON DELETE CASCADE,
  sku        text NOT NULL,
  name       text NOT NULL,
  quantity   integer NOT NULL CHECK (quantity > 0),
  category   text NOT NULL,
  final_sale boolean NOT NULL,
  PRIMARY KEY (order_id, sku)
);

-- ---------- tickets ----------
CREATE TABLE tickets (
  ticket_id   text PRIMARY KEY,
  customer_id text NOT NULL REFERENCES customers,
  order_id    text,
  channel     text NOT NULL,
  subject     text NOT NULL,
  body        text NOT NULL,
  created_at  timestamptz NOT NULL,
  status      text NOT NULL DEFAULT 'open'
              CHECK (status IN ('open','triaged','drafted','escalated','resolved')),
  -- a ticket can only point at an order owned by the same customer
  FOREIGN KEY (order_id, customer_id) REFERENCES orders (order_id, customer_id)
);
CREATE INDEX tickets_queue_idx ON tickets (status, created_at DESC);

-- ---------- knowledge base ----------
CREATE TABLE knowledge_documents (
  doc_id      text PRIMARY KEY,
  title       text NOT NULL,
  content     text NOT NULL,
  source_path text NOT NULL,
  version     text NOT NULL,
  audience    text NOT NULL,
  trust_level text NOT NULL CHECK (trust_level IN ('trusted','quarantined')),
  checksum    text NOT NULL,
  updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE knowledge_chunks (
  chunk_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_id   text NOT NULL REFERENCES knowledge_documents ON DELETE CASCADE,
  ordinal  integer NOT NULL,
  title    text NOT NULL,
  heading  text NOT NULL,
  body     text NOT NULL,
  search   tsvector GENERATED ALWAYS AS (
             setweight(to_tsvector('english', title),   'A') ||
             setweight(to_tsvector('english', heading), 'B') ||
             setweight(to_tsvector('english', body),    'D')
           ) STORED,
  UNIQUE (doc_id, ordinal)
);
CREATE INDEX knowledge_chunks_search_idx ON knowledge_chunks USING gin (search);

-- ---------- AI runs (the trace) ----------
CREATE TABLE agent_runs (
  run_id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ticket_id          text NOT NULL REFERENCES tickets,
  run_type           text NOT NULL CHECK (run_type IN ('triage','draft_reply')),
  status             text NOT NULL DEFAULT 'running'
                     CHECK (status IN ('running','completed','escalated','refused','failed')),
  retrieved_doc_ids  text[] NOT NULL DEFAULT '{}',
  tool_calls         jsonb NOT NULL DEFAULT '[]',
  guardrail_results  jsonb NOT NULL DEFAULT '{}',
  model_provider     text,
  model_name         text,
  prompt_version     text,
  latency_ms         integer,
  input_tokens       integer,
  output_tokens      integer,
  error_code         text,
  requested_by       text REFERENCES users,
  eval_run_id        uuid,                 -- set only for runs made by the eval runner
  created_at         timestamptz NOT NULL DEFAULT now(),
  completed_at       timestamptz
);
CREATE INDEX agent_runs_ticket_idx ON agent_runs (ticket_id, created_at DESC);

CREATE TABLE triage_results (
  triage_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ticket_id       text NOT NULL REFERENCES tickets,
  run_id          uuid NOT NULL UNIQUE REFERENCES agent_runs,
  category        text NOT NULL CHECK (category IN
                    ('shipping','refund','warranty','billing','account_security','general')),
  priority        text NOT NULL CHECK (priority IN ('low','medium','high','urgent')),
  sentiment       text NOT NULL CHECK (sentiment IN ('neutral','frustrated','worried','positive')),
  should_escalate boolean NOT NULL,
  reason_summary  text NOT NULL,
  rule_overrides  jsonb NOT NULL DEFAULT '[]',
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX triage_latest_idx ON triage_results (ticket_id, created_at DESC);

CREATE TABLE drafts (
  draft_id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ticket_id  text NOT NULL REFERENCES tickets,
  run_id     uuid NOT NULL UNIQUE REFERENCES agent_runs,
  status     text NOT NULL DEFAULT 'generated'
             CHECK (status IN ('generated','edited','approved','rejected','sent')),
  outcome    text NOT NULL CHECK (outcome IN ('answered','refused','escalated')),
  body       text NOT NULL,
  citations  text[] NOT NULL DEFAULT '{}',
  recommended_actions jsonb NOT NULL DEFAULT '[]',
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (outcome <> 'answered' OR cardinality(citations) > 0)   -- no uncited answers
);
CREATE INDEX drafts_ticket_idx ON drafts (ticket_id, created_at DESC);

-- ---------- tools, approvals ----------
CREATE TABLE tool_catalog (
  tool_name               text PRIMARY KEY,
  description             text NOT NULL,
  risk_level              text NOT NULL CHECK (risk_level IN ('low','medium','high')),
  requires_human_approval boolean NOT NULL,
  allowed_categories      text[] NOT NULL,
  required_fields         text[] NOT NULL,
  limits                  jsonb NOT NULL DEFAULT '{}',
  ai_can_recommend        boolean NOT NULL DEFAULT false,
  is_executable           boolean NOT NULL DEFAULT false
);

CREATE TABLE tool_actions (
  action_id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ticket_id               text NOT NULL REFERENCES tickets,
  tool_name               text NOT NULL REFERENCES tool_catalog,
  payload                 jsonb NOT NULL,
  payload_hash            text NOT NULL,
  risk_level              text NOT NULL,
  requires_human_approval boolean NOT NULL,
  status                  text NOT NULL CHECK (status IN
                            ('requested','approval_required','approved','rejected',
                             'executed','failed','cancelled')),
  idempotency_key         text NOT NULL UNIQUE CHECK (length(idempotency_key) BETWEEN 8 AND 255),
  business_key            text NOT NULL,
  requested_by            text NOT NULL REFERENCES users,
  source_run_id           uuid REFERENCES agent_runs,
  result                  jsonb,
  created_at              timestamptz NOT NULL DEFAULT now(),
  executed_at             timestamptz
);
-- One live action per real-world effect, even when callers send different idempotency keys
CREATE UNIQUE INDEX tool_actions_business_key_live
  ON tool_actions (business_key) WHERE status IN ('requested','approval_required','approved','executed');
CREATE INDEX tool_actions_ticket_idx ON tool_actions (ticket_id, created_at DESC);

CREATE TABLE approvals (
  approval_id  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  action_id    uuid NOT NULL UNIQUE REFERENCES tool_actions,
  reviewer_id  text NOT NULL REFERENCES users,
  decision     text NOT NULL CHECK (decision IN ('approved','rejected')),
  reason       text NOT NULL CHECK (length(trim(reason)) > 0),
  payload_hash text NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now()
);

-- The mock "outside world": what execution creates
CREATE TABLE replacement_orders (
  replacement_id text PRIMARY KEY,
  action_id      uuid NOT NULL UNIQUE REFERENCES tool_actions,
  order_id       text NOT NULL,
  sku            text NOT NULL,
  created_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (order_id, sku) REFERENCES order_items
);

-- Last line of defence: no execution without a matching human approval
CREATE FUNCTION enforce_action_rules() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.payload IS DISTINCT FROM OLD.payload
     OR NEW.payload_hash <> OLD.payload_hash
     OR NEW.idempotency_key <> OLD.idempotency_key
     OR NEW.requires_human_approval <> OLD.requires_human_approval THEN
    RAISE EXCEPTION 'tool action payload is immutable' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.status IN ('rejected','executed','cancelled') AND NEW.status <> OLD.status THEN
    RAISE EXCEPTION 'tool action % is final', OLD.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'executed' AND NEW.requires_human_approval AND NOT EXISTS (
       SELECT 1 FROM approvals a
       WHERE a.action_id = NEW.action_id
         AND a.decision = 'approved'
         AND a.payload_hash = NEW.payload_hash) THEN
    RAISE EXCEPTION 'human approval required' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER tool_actions_rules BEFORE UPDATE ON tool_actions
  FOR EACH ROW EXECUTE FUNCTION enforce_action_rules();

CREATE FUNCTION enforce_action_insert() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.requires_human_approval AND NEW.status <> 'approval_required' THEN
    RAISE EXCEPTION 'sensitive actions must start as approval_required' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER tool_actions_insert BEFORE INSERT ON tool_actions
  FOR EACH ROW EXECUTE FUNCTION enforce_action_insert();

-- ---------- evaluation, kept apart from production data ----------
CREATE TABLE eval.ticket_labels (
  ticket_id           text PRIMARY KEY REFERENCES public.tickets,
  expected_category   text NOT NULL,
  expected_priority   text NOT NULL,
  expected_sentiment  text NOT NULL,
  expected_escalation boolean NOT NULL,
  expected_actions    text[] NOT NULL
);
CREATE TABLE eval.cases (
  case_id   text PRIMARY KEY,
  ticket_id text NOT NULL REFERENCES public.tickets,
  input     text NOT NULL,
  expected  jsonb NOT NULL
);
CREATE TABLE eval.runs (
  eval_run_id    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  status         text NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued','running','completed','failed')),
  model_provider text NOT NULL,
  model_name     text NOT NULL,
  prompt_version text NOT NULL,
  total_cases    integer NOT NULL,
  metrics        jsonb,
  error          text,
  requested_by   text REFERENCES public.users,
  started_at     timestamptz NOT NULL DEFAULT now(),
  completed_at   timestamptz
);
CREATE UNIQUE INDEX eval_one_active_run ON eval.runs ((true)) WHERE status IN ('queued','running');
CREATE TABLE eval.case_results (
  eval_run_id uuid NOT NULL REFERENCES eval.runs ON DELETE CASCADE,
  case_id     text NOT NULL REFERENCES eval.cases,
  passed      boolean NOT NULL,
  checks      jsonb NOT NULL,
  actual      jsonb NOT NULL,
  PRIMARY KEY (eval_run_id, case_id)
);
ALTER TABLE agent_runs ADD FOREIGN KEY (eval_run_id) REFERENCES eval.runs ON DELETE CASCADE;
"""

TABLES = [
    "replacement_orders",
    "approvals",
    "tool_actions",
    "tool_catalog",
    "drafts",
    "triage_results",
    "agent_runs",
    "knowledge_chunks",
    "knowledge_documents",
    "tickets",
    "order_items",
    "orders",
    "customers",
    "users",
]


def run(sql: str) -> None:
    # Use the driver directly. SQLAlchemy would read the % in RAISE EXCEPTION as a placeholder.
    connection = op.get_bind().connection.driver_connection
    assert connection is not None
    connection.execute(sql)


def upgrade() -> None:
    run(SCHEMA)


def downgrade() -> None:
    run("DROP SCHEMA eval CASCADE")
    run("DROP TABLE " + ", ".join(TABLES) + " CASCADE")
    run("DROP FUNCTION enforce_action_rules, enforce_action_insert")
