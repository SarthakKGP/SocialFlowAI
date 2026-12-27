ALTER TABLE conversation_turns ADD COLUMN provider_http_status integer
    CHECK (provider_http_status BETWEEN 100 AND 599);
