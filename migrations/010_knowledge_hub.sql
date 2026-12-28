CREATE TABLE knowledge_profiles (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 account_id text NOT NULL REFERENCES instagram_accounts(id),
 name text NOT NULL, description text NOT NULL DEFAULT '', hours text NOT NULL DEFAULT '',
 contact text NOT NULL DEFAULT '', tone text NOT NULL DEFAULT '', instructions text NOT NULL DEFAULT '',
 faqs text NOT NULL DEFAULT '', active boolean NOT NULL DEFAULT false,
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX knowledge_active_profile ON knowledge_profiles(account_id) WHERE active;
CREATE INDEX knowledge_account_profiles ON knowledge_profiles(account_id,id);
CREATE TABLE knowledge_documents (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 profile_id bigint NOT NULL REFERENCES knowledge_profiles(id),
 filename text NOT NULL, digest text NOT NULL,
 indexed_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (profile_id,digest)
);
CREATE TABLE knowledge_chunks (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 document_id bigint NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
 ordinal integer NOT NULL, page integer, body text NOT NULL,
 embedding real[], embedding_model text,
 UNIQUE(document_id,ordinal)
);
ALTER TABLE conversation_turns ADD COLUMN knowledge_sources jsonb NOT NULL DEFAULT '[]';
ALTER TABLE knowledge_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_chunks ENABLE ROW LEVEL SECURITY;
