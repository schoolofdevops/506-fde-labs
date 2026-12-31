-- Schemas and tables for the support pack. All data is synthetic.
-- `customer` is the customer's data: the lab user can read it and nothing else.
-- `app` is the application's own schema: empty now, the lab user owns it.
CREATE SCHEMA customer;
CREATE SCHEMA app;

CREATE TABLE customer.tickets (
  ticket_id          text PRIMARY KEY CHECK (ticket_id ~ '^TKT-[0-9]{5}$'),
  customer_id        text NOT NULL CHECK (customer_id ~ '^CUS-[0-9]{4}$'),
  category           text NOT NULL,
  subject            text NOT NULL,
  status             text NOT NULL CHECK (status IN ('new', 'open', 'pending_customer', 'resolved', 'closed')),
  created_at         timestamptz NOT NULL,
  first_response_at  timestamptz,
  resolved_at        timestamptz
);

CREATE TABLE customer.ticket_events (
  event_id    bigint PRIMARY KEY,
  ticket_id   text NOT NULL REFERENCES customer.tickets (ticket_id),
  ts          timestamptz NOT NULL,
  kind        text NOT NULL CHECK (kind IN ('status_change', 'handoff', 'reopen')),
  from_value  text,
  to_value    text
);

CREATE TABLE customer.time_spent (
  ticket_id         text PRIMARY KEY REFERENCES customer.tickets (ticket_id),
  queue_minutes     integer NOT NULL,
  evidence_minutes  integer NOT NULL,
  reply_minutes     integer NOT NULL
);

CREATE INDEX ticket_events_ticket ON customer.ticket_events (ticket_id);

COMMENT ON TABLE customer.tickets IS 'One row per ticket. Synthetic. Times are UTC.';
COMMENT ON COLUMN customer.time_spent.queue_minutes IS 'Minutes the ticket waited before anyone worked on it';
COMMENT ON COLUMN customer.time_spent.evidence_minutes IS 'Minutes the analyst spent finding and copying evidence';
COMMENT ON COLUMN customer.time_spent.reply_minutes IS 'Minutes the analyst spent writing the reply';
