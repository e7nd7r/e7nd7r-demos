-- migrate:up
-- A keyed hash of the visitor's IP address.
ALTER TABLE conversations ADD COLUMN visitor text;

CREATE TABLE question_records (
  conversation uuid NOT NULL REFERENCES conversations ON DELETE CASCADE,
  asked_at timestamptz NOT NULL,
  question text NOT NULL,
  answer text NOT NULL,
  -- Null when the answer failed before its first word.
  time_to_first_token interval,
  total_time interval NOT NULL,
  -- With the cached ones.
  input integer NOT NULL,
  cached integer NOT NULL,
  output integer NOT NULL,
  model text NOT NULL,
  tools text[] NOT NULL,
  result text NOT NULL
);

-- Apart from the records, which are deleted with their conversations.
CREATE TABLE monthly_tokens (
  month date PRIMARY KEY,
  input bigint NOT NULL,
  cached bigint NOT NULL,
  output bigint NOT NULL
);

-- migrate:down
DROP TABLE monthly_tokens;
DROP TABLE question_records;
ALTER TABLE conversations DROP COLUMN visitor;
