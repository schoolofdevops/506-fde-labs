-- Tables for the approved note action (module 11). In the schema `app`. Safe to run again. All data is synthetic.

-- One row per approval. The id shown to people is 'apr-' followed by n.
CREATE TABLE IF NOT EXISTS approvals (
  n              bigserial PRIMARY KEY,
  actor          text NOT NULL,                    -- who asked, and the only person who may use it
  tenant         text NOT NULL,
  action         text NOT NULL CHECK (action IN ('add_note')),
  ticket_id      text NOT NULL CHECK (ticket_id ~ '^TKT-[0-9]{5}$'),
  argument_hash  text NOT NULL,                    -- fingerprint of the exact arguments that were approved
  status         text NOT NULL CHECK (status IN ('pending', 'approved', 'expired', 'used')),
  approved_by    text,
  requested_at   timestamptz NOT NULL,
  expires_at     timestamptz NOT NULL,
  used_at        timestamptz
);

-- One row per note that was written, found by the key the caller sent. The primary key is the last line of
-- defence: the database refuses a second row for one key even if the code forgets to look.
CREATE TABLE IF NOT EXISTS note_actions (
  idempotency_key  text PRIMARY KEY,
  argument_hash    text NOT NULL,
  ticket_id        text NOT NULL,
  actor            text NOT NULL,
  approval_id      text,
  result           jsonb NOT NULL,                 -- what the first request was answered with
  created_at       timestamptz NOT NULL DEFAULT now()
);

-- One row per attempt, allowed or not. The id shown to people is 'aud-' followed by n. Rows are only ever added.
CREATE TABLE IF NOT EXISTS audit_log (
  n               bigserial PRIMARY KEY,
  ts              timestamptz NOT NULL DEFAULT now(),
  actor           text NOT NULL,
  tenant          text NOT NULL,
  action          text NOT NULL,                   -- request_approval, approve, add_note
  target          text NOT NULL,                   -- the ticket id, or the approval id for approve
  evidence_ids    text[] NOT NULL DEFAULT '{}',
  decision        text NOT NULL CHECK (decision IN ('allowed', 'denied', 'replayed', 'failed')),
  reason          text NOT NULL DEFAULT '',        -- the error code when the decision is denied or failed
  approval_id     text,
  correlation_id  text NOT NULL DEFAULT ''
);
