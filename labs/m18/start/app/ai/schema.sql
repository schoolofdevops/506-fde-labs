-- Settings the customer's administrator can change while the app runs (module 10). In the schema `app`.
-- Safe to run again.
CREATE TABLE IF NOT EXISTS settings (
  name        text PRIMARY KEY CHECK (name IN ('GENERATION_ENABLED', 'EXTERNAL_MODEL_CALLS')),
  value       text NOT NULL CHECK (value IN ('on', 'off')),
  updated_by  text NOT NULL,
  updated_at  timestamptz NOT NULL DEFAULT now()
);
