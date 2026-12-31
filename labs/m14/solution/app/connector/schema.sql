-- The connector's own tables. They live in the schema `app`; the connection sets search_path to it.
-- Safe to run again: every statement says IF NOT EXISTS. All data is synthetic.

CREATE TABLE IF NOT EXISTS synced_tickets (
  ticket_id           text PRIMARY KEY CHECK (ticket_id ~ '^TKT-[0-9]{5}$'),
  customer_id         text NOT NULL,
  category            text NOT NULL,
  subject             text NOT NULL,
  status              text NOT NULL CHECK (status IN ('new', 'open', 'pending_customer', 'resolved', 'closed')),
  created_at          timestamptz NOT NULL,
  source_modified_at  timestamptz NOT NULL,   -- when the ticketing system last changed it (UTC)
  source_ts           text NOT NULL,          -- the modified_at value exactly as the source sent it
  synced_at           timestamptz NOT NULL DEFAULT now(),
  run_id              text NOT NULL           -- the run that last wrote this row
);

-- Where the next incremental run starts reading. One row per source.
CREATE TABLE IF NOT EXISTS sync_state (
  source            text PRIMARY KEY,
  last_modified_at  timestamptz NOT NULL,
  run_id            text NOT NULL,
  updated_at        timestamptz NOT NULL DEFAULT now()
);

-- One row per run, with the report as it was printed.
CREATE TABLE IF NOT EXISTS sync_runs (
  run_id       text PRIMARY KEY,
  mode         text NOT NULL,
  started_at   timestamptz NOT NULL,
  finished_at  timestamptz NOT NULL,
  report       jsonb NOT NULL
);

-- Records the connector would not store, with the reason, so a person can look at them.
CREATE TABLE IF NOT EXISTS sync_quarantine (
  id                 bigserial PRIMARY KEY,
  run_id             text NOT NULL,
  ticket_id          text,
  quarantine_reason  text NOT NULL,
  detail             text NOT NULL,
  raw                jsonb NOT NULL,
  quarantined_at     timestamptz NOT NULL DEFAULT now()
);
