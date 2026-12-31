-- The tables behind the evidence panel. They live in the schema `app`; the connection sets search_path to it.
-- Safe to run again: every statement says IF NOT EXISTS. All data is synthetic.

-- What each customer has bought. NULL in export_limit_per_day means no limit; 0 means no exports at all.
CREATE TABLE IF NOT EXISTS entitlements (
  customer_id           text PRIMARY KEY CHECK (customer_id ~ '^CUS-[0-9]{4}$'),
  plan                  text NOT NULL CHECK (plan IN ('free', 'standard', 'enterprise')),
  seats                 integer NOT NULL CHECK (seats >= 0),
  support_tier          text NOT NULL CHECK (support_tier IN ('community', 'standard', 'priority')),
  export_limit_per_day  integer CHECK (export_limit_per_day >= 0),
  valid_from            date NOT NULL,
  valid_to              date NOT NULL
);

-- Help articles, one row per version.
CREATE TABLE IF NOT EXISTS documents (
  doc_id          text NOT NULL CHECK (doc_id ~ '^DOC-[0-9]{3}$'),
  version         integer NOT NULL CHECK (version >= 1),
  title           text NOT NULL,
  category        text NOT NULL,
  keywords        text NOT NULL,           -- comma separated, lower case
  summary         text NOT NULL,
  effective_date  date NOT NULL,
  authority       text NOT NULL CHECK (authority IN ('policy', 'runbook', 'past_resolution')),
  source_url      text NOT NULL,
  PRIMARY KEY (doc_id, version)
);

-- The analyst's internal note, one per ticket. This is not the ticketing system's note (that write comes in module 11).
CREATE TABLE IF NOT EXISTS ticket_notes (
  ticket_id   text PRIMARY KEY CHECK (ticket_id ~ '^TKT-[0-9]{5}$'),
  body        text NOT NULL,
  updated_by  text NOT NULL,
  tenant      text NOT NULL,
  updated_at  timestamptz NOT NULL DEFAULT now()
);

-- One row each time the page is shown or a note is saved. Later modules count them.
CREATE TABLE IF NOT EXISTS usage_events (
  id         bigserial PRIMARY KEY,
  ts         timestamptz NOT NULL DEFAULT now(),
  ticket_id  text NOT NULL,
  actor      text NOT NULL,
  event      text NOT NULL CHECK (event IN ('eligible', 'exposed', 'used', 'draft_offered', 'draft_accepted',
                                            'draft_edited', 'draft_rejected', 'completed', 'reopened')),
  category   text NOT NULL
);
