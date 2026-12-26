ALTER TABLE dashboard_reply_reviews ADD COLUMN approved_controls_revision timestamptz;

CREATE TABLE manual_dm_attempts (
    review_id bigint PRIMARY KEY REFERENCES dashboard_reply_reviews(id),
    inbound_event_id bigint NOT NULL UNIQUE REFERENCES messages(event_id),
    status text NOT NULL CHECK (status IN ('in_flight','sent','failed','unknown')),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    provider_id text UNIQUE,
    http_status integer,
    meta_code integer,
    meta_subcode integer
);

CREATE TABLE publishing_jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL REFERENCES instagram_accounts(id),
    kind text NOT NULL CHECK (kind IN ('image','reel','story')),
    mime text NOT NULL CHECK (mime IN ('image/jpeg','video/mp4','video/quicktime')),
    media bytea NOT NULL,
    media_sha256 text NOT NULL,
    caption text NOT NULL,
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','scheduled','processing','published','failed','ambiguous','cancelled','expired')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    scheduled_at timestamptz,
    expires_at timestamptz,
    controls_revision timestamptz,
    approval_digest text,
    approved_at timestamptz,
    next_check_at timestamptz,
    claim_until timestamptz,
    stage text CHECK (stage IN ('creating','waiting','checking','publishing')),
    requests integer NOT NULL DEFAULT 0,
    container_id text UNIQUE,
    published_id text UNIQUE,
    http_status integer,
    meta_code integer,
    outcome text,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX publishing_jobs_pending ON publishing_jobs (account_id, next_check_at, scheduled_at, id)
    WHERE state IN ('scheduled','processing');

CREATE TABLE publishing_requests (
    job_id bigint NOT NULL REFERENCES publishing_jobs(id),
    sequence integer NOT NULL,
    stage text NOT NULL CHECK (stage IN ('creating','checking','publishing')),
    reserved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (job_id,sequence)
);
CREATE INDEX publishing_requests_rate ON publishing_requests (reserved_at,stage);

CREATE TABLE autonomous_windows (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL REFERENCES instagram_accounts(id),
    customers text[] NOT NULL,
    media_ids text[] NOT NULL,
    controls_revision timestamptz NOT NULL,
    cutoff_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    outbound_budget integer NOT NULL CHECK (outbound_budget BETWEEN 1 AND 10),
    inference_budget integer NOT NULL CHECK (inference_budget BETWEEN 1 AND 10),
    outbound_used integer NOT NULL DEFAULT 0,
    inference_used integer NOT NULL DEFAULT 0,
    stopped_at timestamptz,
    reason text
);
CREATE UNIQUE INDEX autonomous_one_window ON autonomous_windows ((true)) WHERE stopped_at IS NULL;
CREATE TABLE autonomous_events (
    event_id bigint PRIMARY KEY REFERENCES webhook_events(id),
    window_id bigint NOT NULL REFERENCES autonomous_windows(id),
    outcome text NOT NULL
);

ALTER TABLE manual_dm_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE publishing_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE publishing_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE autonomous_windows ENABLE ROW LEVEL SECURITY;
ALTER TABLE autonomous_events ENABLE ROW LEVEL SECURITY;
