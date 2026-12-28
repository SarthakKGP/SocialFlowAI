ALTER TABLE publishing_jobs ADD COLUMN schedule_revision integer NOT NULL DEFAULT 0;

CREATE TABLE publishing_schedule_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id bigint NOT NULL REFERENCES publishing_jobs(id),
    previous_time timestamptz NOT NULL,
    new_time timestamptz NOT NULL,
    actor text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (previous_time <> new_time)
);
ALTER TABLE publishing_schedule_audit ENABLE ROW LEVEL SECURITY;
