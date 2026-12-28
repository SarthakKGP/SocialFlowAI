CREATE TABLE growth_campaigns (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 account_id text NOT NULL REFERENCES instagram_accounts(id),
 brief jsonb NOT NULL, plan jsonb NOT NULL,
 state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','reviewed','active')),
 revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX growth_campaign_account ON growth_campaigns(account_id,id DESC);
CREATE TABLE growth_inferences (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 account_id text NOT NULL REFERENCES instagram_accounts(id),
 campaign_id bigint REFERENCES growth_campaigns(id),
 scheduled_at timestamptz NOT NULL DEFAULT now(), reason text,
 provider_http_status integer, outcome text NOT NULL DEFAULT 'reserved'
);
CREATE INDEX growth_inferences_time ON growth_inferences(scheduled_at);
CREATE VIEW inference_budget_entries WITH (security_invoker=true) AS
 SELECT scheduled_at,reason FROM conversation_turns WHERE provider_requested
 UNION ALL SELECT scheduled_at,reason FROM growth_inferences;
CREATE TABLE growth_links (
 event_id bigint PRIMARY KEY REFERENCES webhook_events(id),
 campaign_id bigint NOT NULL REFERENCES growth_campaigns(id),
 linked_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX growth_links_campaign ON growth_links(campaign_id);
CREATE TABLE growth_conversations (
 conversation_id bigint PRIMARY KEY REFERENCES conversations(id),
 campaign_id bigint NOT NULL REFERENCES growth_campaigns(id),
 linked_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE growth_rule_drafts (
 campaign_id bigint NOT NULL REFERENCES growth_campaigns(id),
 revision integer NOT NULL, rule_id bigint NOT NULL UNIQUE REFERENCES automation_rules(id),
 PRIMARY KEY (campaign_id,revision)
);
CREATE TABLE lead_status_audit (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 conversation_id bigint NOT NULL REFERENCES conversation_leads(conversation_id),
 previous_status text NOT NULL,new_status text NOT NULL,changed_at timestamptz NOT NULL DEFAULT now(),actor text NOT NULL
);
ALTER TABLE growth_campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE growth_inferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE growth_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE growth_conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE growth_rule_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE lead_status_audit ENABLE ROW LEVEL SECURITY;
