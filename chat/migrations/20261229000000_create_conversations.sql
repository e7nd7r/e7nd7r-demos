-- migrate:up
CREATE TABLE conversations (
  id uuid PRIMARY KEY,
  started_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE messages (
  conversation uuid REFERENCES conversations ON DELETE CASCADE,
  number integer,
  role text NOT NULL,
  content jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (conversation, number)
);

-- migrate:down
DROP TABLE messages;
DROP TABLE conversations;
