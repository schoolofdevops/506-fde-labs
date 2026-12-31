-- The stored observation (module 18). In the schema `app`. Safe to run again. All data is synthetic.

-- One row per event of one analyst working one ticket. `detail` holds the keys beyond event and time (edit_pct, reached, draft_offered).
CREATE TABLE IF NOT EXISTS session_events (
  id         bigserial PRIMARY KEY,
  session    text NOT NULL,
  analyst    text NOT NULL,
  ticket_id  text NOT NULL,
  seq        int  NOT NULL,
  t_s        int  NOT NULL,
  event      text NOT NULL,
  detail     jsonb NOT NULL DEFAULT '{}'::jsonb
);
