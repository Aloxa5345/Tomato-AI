# 🍅 Tomato AI Platform

A centralized AI gateway platform for 40 product teams. One OpenAI-compatible API in front of
multiple LLM providers, with routing, fallback, budgets, semantic caching, PII guardrails,
prompt evaluation, full observability, and a working AI refund agent.

**Repo:** https://github.com/Aloxa5345/Tomato-AI

---

## Architecture

```
                        ┌──────────────────────────┐
   Product teams  ─────▶│  React Admin Dashboard    │  :3000
   (40 teams)           └──────────┬───────────────┘
                                   │
                    ┌──────────────┴───────────────┐
                    │       Tomato Gateway          │  :8000  (data plane)
                    │  POST /v1/chat/completions   │
                    │  • Bearer-key auth           │
                    │  • RPM + budget enforcement  │
                    │  • PII redaction + topics    │
                    │  • Semantic cache (pgvector)│
                    │  • Routing + fallback + CB  │
                    │  • SSE streaming + tools     │
                    └───┬─────────┬─────────┬─────┘
                        │         │         │
              ┌─────────▼──┐ ┌────▼────┐ ┌──▼──────────┐
              │   OpenAI   │ │Anthropic│ │  (extensible)│
              └────────────┘ └─────────┘ └──────────────┘
                        │
          traces (fire-and-forget, Redis Stream)
                        │
        ┌───────────────▼──────────────┐      ┌────────────────────┐
        │  Trace Pipeline (consumer)    │      │  Control Plane       │  :8001 (admin API)
        │  writes traces → Postgres    │      │  teams, keys, budgets│
        └──────────────────────────────┘      └────────────────────┘

        ┌──────────────────────────────┐      ┌────────────────────┐
        │  Refund Agent (reference app)│      │  Eval Runner        │
        │  tool-calling agent → gateway│      │  prompt A/B testing │
        └──────────────────────────────┘      └────────────────────┘

             Postgres (pgvector)  ·  Redis (rate limits, streams)
```

| Service | Port | Purpose |
|---|---|---|
| Gateway | 8000 | Data plane: `/v1/chat/completions`, `/api/*` observability |
| Control plane | 8001 | Admin API: teams, API keys, budgets |
| Refund agent | 8002 | Reference tool-calling application |
| Trace pipeline | — | Consumes Redis stream → writes traces to Postgres |
| Eval runner | — | Executes pending prompt A/B eval runs |
| Frontend | 3000 | React admin dashboard |

---

## The eight mandatory features

### M1 — OpenAI-compatible gateway
`POST /v1/chat/completions` accepts the OpenAI request shape (`model`, `messages`, `stream`,
`tools`, `tool_choice`, …) and returns the OpenAI response shape (`choices`, `usage`).
Both providers' responses are normalized into one wire format, so existing OpenAI clients
work unchanged. Tomato-specific metadata (provider, cost, cache hit, fallback) rides in
`X-Tomato-*` response headers instead of polluting the body.

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer tm-…" -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Hello"}]}'
```

Streaming (`"stream": true`) returns SSE chunks (`data: {…}\n\n`), ending with `data: [DONE]\n\n`.

### M2 — Routing, fallback, retries, circuit breaker
- Routing policies per team: `cheapest`, `fastest`, `best_quality`. `model="auto"` uses the
  team's policy to pick the provider, then the provider's default model.
- Provider adapters map every provider error to typed errors; 429/5xx/timeout are retried
  with exponential backoff + jitter, other errors fall through immediately.
- After retries are exhausted the next provider in the ranking is tried automatically
  (`fallback_used=true` surfaces in the trace and the `X-Tomato-Fallback-Used` header).
- A per-provider circuit breaker (closed → open → half-open → closed) fast-fails providers
  that are down, and probes them again after a cooldown.
- Chaos header for demos and tests: `X-Tomato-Chaos: fail-provider=openai` makes that
  provider fail for one request only, proving fallback works without tripping the breaker.

### M3 — Budgets and rate limiting
- Per-team token budget and INR budget, enforced before any provider call; over-budget
  requests get HTTP 429 with a reason.
- Per-API-key requests-per-minute limit using a Redis sliding window.
- Both rejections return HTTP 429 with `Retry-After` and `X-RateLimit-*` headers.
- Every completion writes a usage record with provider-reported token counts and INR cost.

### M4 — Semantic cache (pgvector)
- Prompt embeddings are stored as `vector(1536)` with an IVFFlat cosine index.
- Cache lookups are scoped to the team and model, gated by a configurable similarity
  threshold (0.92) and TTL (1 h), and never apply to tool-calling requests.
- Hits are served instantly with zero recorded cost; `hit_count` per entry feeds the
  `GET /api/cache/hit-rate` and `/api/cache/stats` endpoints shown on the dashboard.

### M5 — Guardrails (PII + policies + schema)
- Regex redaction for Indian phone numbers, emails, Aadhaar and PAN, applied to messages
  **before** they are sent to any provider and before traces are published.
- Per-team blocked-topic lists; a match returns HTTP 400 naming the blocked topic.
- Optional `output_schema` validates model output as JSON; on failure exactly one repair
  retry asks the model to return valid JSON only.

### M6 — Prompt registry and eval engine
- Prompts are versioned rows (`UNIQUE(name, version)`) with auto-detected `{{variables}}`.
- Promotion (`POST /api/prompts/{name}/promote`) flips which version is active — no redeploy.
- Eval datasets hold input/expected-output items; an eval run compares prompt A vs B
  (each optionally on a different model) across **accuracy, latency, and INR cost**, and
  names a winner per metric.

### M7 — Observability
- One trace per request: provider, model, tokens, cost, latency, cache hit, fallback,
  routing policy, status. Traces are published fire-and-forget to a Redis Stream and
  persisted asynchronously, so tracing never blocks the hot path.
- `GET /api/dashboard` computes per-team request volume, error rate, p50/p95 latency
  (SQL `PERCENTILE_CONT`) and total spend. `GET /api/traces` serves the trace browser.

### M8 — Refund agent (reference application)
- A tool-calling agent with three tools over a mock order database: `get_order`,
  `check_refund_eligibility`, `process_refund`.
- Every LLM call goes through the gateway (`/v1/chat/completions`) using a team API key —
  the agent never talks to OpenAI or Anthropic directly.
- The UI shows the tool-call trace, per-call provider/latency/cost/cache, and the updated
  order state after a processed refund.

---

## Quick start

### With Docker (recommended)

```bash
cp .env.example .env      # add OPENAI_API_KEY / ANTHROPIC_API_KEY
docker compose up --build
```

Then:

| URL | What |
|---|---|
| http://localhost:3000 | Admin dashboard |
| http://localhost:8000/docs | Gateway Swagger |
| http://localhost:8001/docs | Control-plane Swagger |
| http://localhost:8002/orders | Refund agent mock orders |

Create a team and key from the dashboard's **Teams** page (or `POST :8001/teams` with the
`X-Admin-Key` header), copy the returned `tm-…` key, and call the gateway with it.

### Without Docker

You need PostgreSQL (with the `vector` and `uuid-ossp` extensions) and Redis reachable
locally, then apply the schema:

```bash
psql "$DATABASE_URL" -f infra/postgres/init.sql
```

Run services individually (each reads `.env` in the repo root):

```bash
# gateway
cd gateway && uvicorn app.main:app --port 8000

# control plane
cd control_plane && uvicorn app.main:app --port 8001

# trace pipeline
cd trace_pipeline && python -m app.consumer

# refund agent
cd agent && uvicorn app.main:app --port 8002

# frontend
cd frontend && npm install && npm start
```

---

## Configuration (`.env`)

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | Provider credentials; a provider registers only if its key is set |
| `ADMIN_API_KEY` | Control-plane admin header |
| `DATABASE_URL` / `REDIS_URL` | Infrastructure DSNs |
| `CACHE_SIMILARITY_THRESHOLD` / `CACHE_TTL_SECONDS` | Semantic-cache tuning |
| `CB_FAILURE_THRESHOLD` / `CB_RECOVERY_TIMEOUT_SECS` | Circuit-breaker tuning |
| `EVAL_MODE` | Enables `/api/eval/*` test hooks (team + provider listing) |

See `.env.example` for the full list.

## API-key security

Keys are generated as `tm-` + 32 random URL-safe bytes, shown once at creation, and stored
only as SHA-256 hashes. The gateway authenticates each request by hashing the presented
Bearer token and matching the active key row. Revoking a key takes effect immediately.

---

## Verification

The full suite runs without any infrastructure:

```bash
python scripts/test_final.py        # 181 checks: M1–M8, streaming/tools, chaos, routing, auth, budgets, PII
```

Additional suites written during development:

```bash
python scripts/test_phase2.py       # providers, adapters, routing, retries, circuit breaker
python scripts/test_phase3.py       # budgets, rate limits, Redis, pgvector, cache, hit-rate UI
python scripts/test_phase4_guardrails.py   # PII patterns + blocked topics + JSON schema repair
python scripts/test_phase5_evals.py        # prompt registry, variables, eval engine, promotion
python scripts/test_phase6_dashboard.py    # dashboard, teams, keys, agent, traces
python scripts/check_m2.py … check_m8.py  # per-milestone audits
```

A 20-minute demo script lives in [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md).

---

## Repository layout

```
gateway/          data plane — chat completions, cache, routing, guardrails, observability
control_plane/    admin API — teams, keys, budgets
trace_pipeline/   Redis-stream consumer → traces table
eval_runner/      background prompt A/B eval executor
agent/            refund-resolution tool-calling agent + mock orders
frontend/         React (Vite) admin dashboard
infra/postgres/   init.sql — schema, extensions, indexes
scripts/          verification suites and milestone audits
```
