ALTER TABLE conversations
    ADD COLUMN automation_paused boolean NOT NULL DEFAULT false,
    ADD COLUMN human_takeover boolean NOT NULL DEFAULT false,
    ADD COLUMN status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','needs_attention','closed')),
    ADD COLUMN consent_event_id bigint REFERENCES webhook_events(id),
    ADD COLUMN created_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();

CREATE INDEX conversations_account_activity ON conversations (account_id, last_inbound_at DESC, id DESC);
CREATE INDEX messages_conversation_order ON messages (conversation_id, occurred_at DESC, event_id DESC);

CREATE TABLE conversation_leads (
    conversation_id bigint PRIMARY KEY REFERENCES conversations(id),
    name text, email text, phone text, interest text, experience text, requirements text,
    status text NOT NULL DEFAULT 'new' CHECK (status IN ('new','qualified','closed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE conversation_turns (
    event_id bigint PRIMARY KEY REFERENCES messages(event_id),
    status text NOT NULL CHECK (status IN ('generating','draft','dry_run','skipped','failed','in_flight','sent','unknown')),
    reason text,
    reply text,
    intent text,
    needs_human boolean NOT NULL DEFAULT false,
    provider_requested boolean NOT NULL DEFAULT false,
    scheduled_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    provider_id text UNIQUE,
    http_status integer,
    meta_code integer,
    meta_subcode integer,
    dispatch_at timestamptz
);
CREATE INDEX conversation_turn_budget ON conversation_turns (scheduled_at) WHERE provider_requested;
CREATE INDEX conversation_turn_dispatch ON conversation_turns (dispatch_at) WHERE dispatch_at IS NOT NULL;

CREATE TABLE conversation_approvals (
    event_id bigint PRIMARY KEY REFERENCES conversation_turns(event_id),
    expires_at timestamptz NOT NULL,
    stopped_at timestamptz
);
CREATE UNIQUE INDEX one_conversation_approval ON conversation_approvals ((true)) WHERE stopped_at IS NULL;

CREATE TABLE conversation_control_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id bigint NOT NULL REFERENCES conversations(id),
    automation_paused boolean NOT NULL,
    human_takeover boolean NOT NULL,
    actor text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE conversation_leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_turns ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_control_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_approvals ENABLE ROW LEVEL SECURITY;
