-- Release state (module 15). In the schema `app`. Safe to run again. All data is synthetic.

-- One row: how far the new version has been let out.
CREATE TABLE IF NOT EXISTS release_state (
  id          int PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  stage       text NOT NULL CHECK (stage IN ('replay', 'shadow', 'opt_in', 'general')),
  changed_by  text NOT NULL,
  changed_at  timestamptz NOT NULL DEFAULT now()
);

-- The people who are shown the new version in the opt-in stage.
CREATE TABLE IF NOT EXISTS release_cohort (
  user_name  text PRIMARY KEY,
  added_by   text NOT NULL,
  added_at   timestamptz NOT NULL DEFAULT now()
);

-- One row each time the assist step ran on a page request: hidden (shadow) or shown (served).
CREATE TABLE IF NOT EXISTS release_runs (
  n               bigserial PRIMARY KEY,
  ts              timestamptz NOT NULL DEFAULT now(),
  mode            text NOT NULL CHECK (mode IN ('shadow', 'served')),
  stage           text NOT NULL,
  ticket_id       text NOT NULL,
  actor           text NOT NULL,
  correlation_id  text NOT NULL DEFAULT '',
  decision        text,                              -- draft, escalate, or null when no model could be asked
  reason          text NOT NULL DEFAULT '',
  source          text NOT NULL DEFAULT 'none',
  calls           int NOT NULL DEFAULT 0,
  cost_units      int NOT NULL DEFAULT 0,
  latency_ms      int NOT NULL DEFAULT 0,            -- the model's own time, as recorded
  elapsed_ms      int NOT NULL DEFAULT 0,            -- the time the assist step really took in this app
  cited           text[] NOT NULL DEFAULT '{}',
  given           text[] NOT NULL DEFAULT '{}'
);

-- One row per run of the release gate: the fingerprint of the code it looked at and whether it passed.
CREATE TABLE IF NOT EXISTS release_gates (
  n            bigserial PRIMARY KEY,
  ts           timestamptz NOT NULL DEFAULT now(),
  fingerprint  text NOT NULL,
  passed       boolean NOT NULL,
  detail       text NOT NULL
);
