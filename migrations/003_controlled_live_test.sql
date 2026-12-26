CREATE TABLE controlled_live_tests (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL REFERENCES instagram_accounts(id),
    rule_id bigint NOT NULL REFERENCES automation_rules(id),
    rule_updated_at timestamptz NOT NULL,
    media_id text NOT NULL,
    customer_id text NOT NULL CHECK (customer_id <> account_id),
    marker text NOT NULL CHECK (length(marker) BETWEEN 1 AND 128),
    cutoff_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL CHECK (expires_at > cutoff_at),
    max_age_minutes integer NOT NULL CHECK (max_age_minutes BETWEEN 1 AND 60),
    event_id bigint UNIQUE REFERENCES webhook_events(id),
    stopped_at timestamptz,
    stop_reason text,
    CHECK ((stopped_at IS NULL) = (stop_reason IS NULL))
);
CREATE UNIQUE INDEX one_active_controlled_live_test
    ON controlled_live_tests ((true)) WHERE stopped_at IS NULL;
ALTER TABLE controlled_live_tests ENABLE ROW LEVEL SECURITY;
