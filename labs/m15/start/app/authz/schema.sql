-- The list of users whose access was taken away (module 14). In the schema `app`. Safe to run again. All data is synthetic.
CREATE TABLE IF NOT EXISTS revocations (
  user_name   text PRIMARY KEY,
  revoked_by  text NOT NULL,
  reason      text NOT NULL,
  revoked_at  timestamptz NOT NULL DEFAULT now()
);
