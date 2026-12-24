-- Enable pgvector for semantic cache
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ─── Teams ───────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS teams (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name            TEXT NOT NULL UNIQUE,
    routing_policy  TEXT NOT NULL DEFAULT 'cheapest',  -- cheapest | fastest | best_quality
    budget_inr      NUMERIC(14,4),
    budget_tokens   BIGINT,
    blocked_topics  TEXT[] DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ─── API Keys ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS api_keys (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    team_id     UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    key_hash    TEXT NOT NULL UNIQUE,
    rpm_limit   INTEGER DEFAULT 60,
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- ─── Usage Records ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS usage_records (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    team_id         UUID NOT NULL REFERENCES teams(id),
    api_key_id      UUID NOT NULL REFERENCES api_keys(id),
    provider        TEXT NOT NULL,
    model           TEXT NOT NULL,
    prompt_tokens   INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens    INTEGER NOT NULL DEFAULT 0,
    cost_inr        NUMERIC(14,6) NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ─── Traces ───────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS traces (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id      TEXT NOT NULL,
    team_id         UUID REFERENCES teams(id),
    provider        TEXT,
    model           TEXT,
    prompt_tokens   INTEGER,
    completion_tokens INTEGER,
    cost_inr        NUMERIC(14,6),
    latency_ms      INTEGER,
    cache_hit       BOOLEAN DEFAULT FALSE,
    fallback_used   BOOLEAN DEFAULT FALSE,
    routing_policy  TEXT,
    status          TEXT,   -- success | error | blocked
    error_message   TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ─── Prompt Registry ──────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS prompts (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name        TEXT NOT NULL,
    version     INTEGER NOT NULL DEFAULT 1,
    content     TEXT NOT NULL,
    variables   TEXT[] DEFAULT '{}',
    is_active   BOOLEAN DEFAULT FALSE,
    team_id     UUID REFERENCES teams(id),
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(name, version)
);

-- ─── Eval Datasets ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS eval_datasets (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name        TEXT NOT NULL,
    items       JSONB NOT NULL DEFAULT '[]',
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- ─── Eval Runs ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS eval_runs (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name            TEXT NOT NULL,
    prompt_a_id     UUID REFERENCES prompts(id),
    prompt_b_id     UUID REFERENCES prompts(id),
    model_a         TEXT NOT NULL,
    model_b         TEXT NOT NULL,
    dataset_id      UUID REFERENCES eval_datasets(id),
    status          TEXT DEFAULT 'pending',  -- pending | running | completed | failed
    results         JSONB,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    completed_at    TIMESTAMPTZ
);

-- ─── Semantic Cache Embeddings ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS cache_embeddings (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    team_id         UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    cache_key       TEXT NOT NULL,
    embedding       vector(1536),
    request_hash    TEXT NOT NULL,
    response        TEXT NOT NULL,
    model           TEXT NOT NULL,
    hit_count       INTEGER DEFAULT 0,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    expires_at      TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cache_embeddings_team ON cache_embeddings(team_id);
CREATE INDEX IF NOT EXISTS idx_cache_embeddings_embedding ON cache_embeddings
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- ─── Circuit Breaker State ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS circuit_breaker_state (
    provider        TEXT PRIMARY KEY,
    state           TEXT DEFAULT 'closed',  -- closed | open | half_open
    failure_count   INTEGER DEFAULT 0,
    last_failure    TIMESTAMPTZ,
    opened_at       TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Seed circuit breaker rows
INSERT INTO circuit_breaker_state (provider) VALUES ('openai'), ('anthropic'), ('gemini')
ON CONFLICT DO NOTHING;

-- ─── Indexes ──────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_usage_team_created ON usage_records(team_id, created_at);
CREATE INDEX IF NOT EXISTS idx_traces_team_created ON traces(team_id, created_at);
CREATE INDEX IF NOT EXISTS idx_traces_request_id ON traces(request_id);
