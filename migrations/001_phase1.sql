CREATE TABLE instagram_accounts (
    id text PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE webhook_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL REFERENCES instagram_accounts(id),
    kind text NOT NULL CHECK (kind IN ('comment', 'message')),
    external_id text NOT NULL,
    actor_id text NOT NULL,
    occurred_at timestamptz,
    body text NOT NULL,
    media_id text,
    excluded_reason text,
    received_at timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz,
    UNIQUE (account_id, kind, external_id)
);
CREATE INDEX webhook_pending ON webhook_events (account_id, id) WHERE processed_at IS NULL;

CREATE TABLE automation_rules (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL REFERENCES instagram_accounts(id),
    name text NOT NULL,
    keywords text[] NOT NULL CHECK (cardinality(keywords) > 0),
    enabled boolean NOT NULL DEFAULT false,
    media_id text,
    public_reply text,
    private_reply text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (public_reply IS NOT NULL OR private_reply IS NOT NULL),
    UNIQUE (account_id, name)
);

CREATE TABLE automation_executions (
    event_id bigint PRIMARY KEY REFERENCES webhook_events(id),
    rule_id bigint REFERENCES automation_rules(id),
    outcome text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE outbound_message_attempts (
    event_id bigint NOT NULL REFERENCES automation_executions(event_id),
    action text NOT NULL CHECK (action IN ('public', 'private')),
    outcome text NOT NULL,
    http_status integer,
    meta_code integer,
    meta_subcode integer,
    provider_id text,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    PRIMARY KEY (event_id, action)
);
CREATE INDEX outbound_attempt_window ON outbound_message_attempts (started_at);

CREATE TABLE conversations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL REFERENCES instagram_accounts(id),
    contact_id text NOT NULL,
    last_inbound_at timestamptz NOT NULL,
    UNIQUE (account_id, contact_id)
);

CREATE TABLE messages (
    event_id bigint PRIMARY KEY REFERENCES webhook_events(id),
    conversation_id bigint NOT NULL REFERENCES conversations(id),
    provider_id text NOT NULL,
    occurred_at timestamptz NOT NULL,
    UNIQUE (conversation_id, provider_id)
);

CREATE TABLE application_settings (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    automation_enabled boolean NOT NULL DEFAULT false,
    dry_run boolean NOT NULL DEFAULT true,
    writes_per_minute integer NOT NULL DEFAULT 2 CHECK (writes_per_minute BETWEEN 1 AND 10),
    blocked_until timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO application_settings DEFAULT VALUES;

-- Keep database API roles without policies from accessing application data.
ALTER TABLE instagram_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE webhook_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE automation_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE automation_executions ENABLE ROW LEVEL SECURITY;
ALTER TABLE outbound_message_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE application_settings ENABLE ROW LEVEL SECURITY;
