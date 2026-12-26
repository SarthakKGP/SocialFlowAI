CREATE TABLE dashboard_reply_reviews (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id bigint NOT NULL REFERENCES conversations(id),
    inbound_event_id bigint NOT NULL REFERENCES messages(event_id),
    source text NOT NULL CHECK (source IN ('manual','ai')),
    body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 1000),
    created_at timestamptz NOT NULL DEFAULT now(),
    approved_at timestamptz,
    approved_by text,
    CHECK ((approved_at IS NULL) = (approved_by IS NULL))
);
CREATE INDEX dashboard_review_history ON dashboard_reply_reviews (conversation_id, id DESC);
ALTER TABLE dashboard_reply_reviews ENABLE ROW LEVEL SECURITY;
