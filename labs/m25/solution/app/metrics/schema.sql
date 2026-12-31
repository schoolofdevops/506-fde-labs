-- The practice weeks (module 19). In the schema `app`. Safe to run again. SEEDED PRACTICE DATA: made for this lab, not Corvane's cases.

-- One row per case of the practice weeks. The flags are 0 or 1. `minutes` is set only for a finished case.
CREATE TABLE IF NOT EXISTS practice_cases (
  case_id    text PRIMARY KEY,
  week       int NOT NULL,
  category   text NOT NULL,
  level      text NOT NULL,
  eligible   smallint NOT NULL,
  exposed    smallint NOT NULL,
  used       smallint NOT NULL,
  as_is      smallint NOT NULL,
  edited     smallint NOT NULL,
  rejected   smallint NOT NULL,
  completed  smallint NOT NULL,
  minutes    int,
  reopened   smallint NOT NULL
);
