-- Runs once, the first time the Postgres volume is created.
CREATE TABLE IF NOT EXISTS tickets (
    id               BIGSERIAL PRIMARY KEY,
    received_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    channel          TEXT NOT NULL,
    customer_name    TEXT,
    customer_email   TEXT NOT NULL,
    subject          TEXT NOT NULL,
    message          TEXT NOT NULL,
    category         TEXT NOT NULL,
    priority         TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3')),
    language         TEXT,
    summary          TEXT,
    suggested_reply  TEXT,
    needs_human      BOOLEAN NOT NULL,
    priority_reason  TEXT,
    classified_by    TEXT NOT NULL,          -- model id, or 'fallback' when the AI step failed
    error            TEXT
);

CREATE INDEX IF NOT EXISTS tickets_queue_idx ON tickets (priority, received_at) WHERE needs_human;

-- What the support lead opens in the morning.
CREATE OR REPLACE VIEW triage_queue AS
SELECT id, received_at, priority, category, subject, summary, customer_email
FROM tickets
WHERE needs_human
ORDER BY priority, received_at;
