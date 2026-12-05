-- Storage for seed data and saved runs. Safe to re-run.
-- Each table keeps a few key columns for filtering plus the full source document.

CREATE TABLE IF NOT EXISTS cases (
    case_id  text PRIMARY KEY,
    split    text NOT NULL CHECK (split IN ('dev', 'heldout')),
    payer_id text NOT NULL,
    doc      jsonb NOT NULL
);

-- One row per revision of a criterion, so an older claim still finds its text.
CREATE TABLE IF NOT EXISTS policy_chunks (
    criterion_id   text NOT NULL,
    effective_date date NOT NULL,
    document_id    text NOT NULL,
    end_date       date NULL,
    doc            jsonb NOT NULL,
    PRIMARY KEY (criterion_id, effective_date)
);

CREATE TABLE IF NOT EXISTS payer_rules (
    payer_id text PRIMARY KEY,
    doc      jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS code_tables (
    name text PRIMARY KEY,
    doc  jsonb NOT NULL
);

-- decision_outcome: did the model decide. review_outcome: what review produced
-- (null for runs saved before review existed).
CREATE TABLE IF NOT EXISTS saved_runs (
    id               bigserial PRIMARY KEY,
    source_file      text UNIQUE NOT NULL,
    case_id          text NOT NULL,
    ts               timestamptz NOT NULL,
    decision_outcome text NOT NULL,
    action           text NULL,
    criterion_id     text NULL,
    review_outcome   text NULL,
    response_model   text NULL,
    effort           text NOT NULL,
    cost_usd         numeric NULL,
    prompt_sha256    text NOT NULL,
    doc              jsonb NOT NULL
);

CREATE INDEX IF NOT EXISTS saved_runs_case_ts ON saved_runs (case_id, ts);
