CREATE TABLE IF NOT EXISTS documents (
  id BIGSERIAL PRIMARY KEY,
  source_type TEXT NOT NULL CHECK (source_type IN ('sec','federal_register')),
  external_id TEXT NOT NULL,
  title TEXT NOT NULL,
  ticker TEXT,
  agency TEXT,
  published_at TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_text TEXT NOT NULL,
  payload_json JSONB NOT NULL DEFAULT '{}',
  status TEXT NOT NULL CHECK (status IN ('pending','skipped','enriched','failed')),
  gate_reason TEXT,
  error TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  document_type TEXT,
  purchase_value NUMERIC NOT NULL DEFAULT 0,
  sale_value NUMERIC NOT NULL DEFAULT 0,
  scheduled_plan INTEGER NOT NULL DEFAULT 0,
  entity_name TEXT,
  search_text TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(source_type, external_id)
);
CREATE INDEX IF NOT EXISTS documents_ticker_idx ON documents(ticker,published_at DESC);
CREATE INDEX IF NOT EXISTS documents_agency_idx ON documents(agency,published_at DESC);
CREATE INDEX IF NOT EXISTS documents_status_idx ON documents(status);
CREATE TABLE IF NOT EXISTS enrichment_attempts (
  id BIGSERIAL PRIMARY KEY,
  document_id BIGINT NOT NULL REFERENCES documents(id),
  attempted_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ingestion_runs (
  id BIGSERIAL PRIMARY KEY,
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at TIMESTAMPTZ,
  source_type TEXT NOT NULL,
  inserted INTEGER NOT NULL DEFAULT 0,
  error TEXT
);
CREATE TABLE IF NOT EXISTS ingestion_state (
  state_key TEXT PRIMARY KEY,
  state_value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS filing_connections (
  connection_key TEXT PRIMARY KEY,
  ticker TEXT,
  facts_json JSONB NOT NULL,
  analysis_json JSONB,
  status TEXT NOT NULL CHECK(status IN ('pending','enriched','failed')),
  active INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS filing_connections_ticker_idx ON filing_connections(ticker,active);
