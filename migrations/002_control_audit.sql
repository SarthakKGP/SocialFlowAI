CREATE TABLE automation_control_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor text NOT NULL,
    operation text NOT NULL,
    rule_id bigint REFERENCES automation_rules(id),
    automation_enabled boolean,
    dry_run boolean,
    writes_per_minute integer,
    rule_enabled boolean,
    changed_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE automation_control_audit ENABLE ROW LEVEL SECURITY;
