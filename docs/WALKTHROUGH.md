# Tomato AI — 20-Minute Live Walkthrough

Timing targets assume the stack is already running (`docker compose up --build`) and the
dashboard is open at http://localhost:3000. Swagger pages: gateway `:8000/docs`,
control plane `:8001/docs`.

| Time | Segment |
|---|---|
| 0:00–2:00 | Problem and architecture |
| 2:00–5:00 | Team + key lifecycle (M-auth, control plane) |
| 5:00–8:00 | Gateway basics: auto routing, streaming, tool calls |
| 8:00–10:00 | Resilience: chaos header, fallback, circuit breaker |
| 10:00–12:30 | Budgets and rate limits (429s live) |
| 12:30–14:00 | Semantic cache (repeat query → HIT) |
| 14:00–15:30 | Guardrails: PII redaction, blocked topic, JSON repair |
| 15:30–17:30 | Prompt registry, variables, promotion, A/B eval |
| 17:30–19:00 | Observability: dashboard, traces, hit rate |
| 19:00–20:00 | Refund agent end-to-end + wrap-up |

---

## 0:00 — Setup sanity (before you start talking)

- Dashboard sidebar shows **Gateway online**.
- Circuit-breaker panel lists the providers whose keys are in `.env`.
- One team exists with a copied `tm-…` key (export as `KEY` in your shell).

## 2:00 — Team + key lifecycle

1. **Teams** page → create a team: name `demo`, policy `cheapest`, budget ₹10,
   RPM 60, blocked topic `violence`.
2. Point out that the raw key is displayed once; the list shows only key IDs.
3. Show `POST /teams/{id}/keys` → second key, then revoke it. Mention SHA-256-at-rest.

## 5:00 — Gateway basics

```bash
# model=auto resolves through the team policy
curl -s :8000/v1/chat/completions -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Say PONG"}]}' -i
```

Call out the response headers: `X-Tomato-Provider`, `X-Tomato-Model`,
`X-Tomato-Cost-INR`, `X-Tomato-Latency-Ms`. Then:

- Switch the team policy to `best_quality` and repeat → provider changes.
- Add `"stream": true` and show SSE chunks ending in `data: [DONE]`.
- Send a `tools` payload (weather-style function) → response contains
  `tool_calls` with id/name/arguments in OpenAI format.

## 8:00 — Resilience

```bash
curl -s :8000/v1/chat/completions -H "Authorization: Bearer $KEY" \
  -H 'X-Tomato-Chaos: fail-provider=openai' -H 'Content-Type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Say PONG"}]}' -i
```

- Response still succeeds; header shows `X-Tomato-Fallback-Used: true`, provider is anthropic.
- Note: chaos is request-scoped and never trips the circuit breaker — repeat it, breaker stays closed.
- Swagger: `GET /api/providers/status` shows breaker states.

## 10:00 — Budgets and rate limits

- Create a team with RPM 2; fire three quick requests → third gets HTTP 429 with
  `Retry-After` and `X-RateLimit-*` headers.
- Set a team budget to ₹0.01, make one call, then the next → 429 `Budget exceeded`.
- Teams page → budget bar visibly full; usage-by-provider cards update.

## 12:30 — Semantic cache

1. Send a question; note latency and cost headers.
2. Send the same question again → `X-Tomato-Cache-Hit: true`, ~0 cost, milliseconds of latency.
3. Dashboard stat card **Cache Hit Rate** and the Semantic Cache panel show hits per team.
4. Mention the safety properties: team-scoped, model-scoped, similarity threshold 0.92, TTL 1 h,
   and tool-calling requests are never cached.

## 14:00 — Guardrails

```bash
# PII redaction — provider never sees the raw values
curl -s :8000/v1/chat/completions -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"My phone is 9876543210 and email a@b.com — summarize"}]}'
```

- Blocked topic: send a message containing `violence` for the earlier team → HTTP 400 naming the topic.
- JSON repair: send a request with `output_schema` requiring `{"decision": "APPROVE|REJECT"}` and a
  prompt biased to chatter → mention the single automatic repair retry.

## 15:30 — Prompts and evals

1. **Prompts** page → save `refund-classifier` v1 (plain), then v2 (role + reason + `{{customer_name}}`).
2. Use the render panel: fill the variable, click Render Preview, show substitution and the
   missing-variable warning.
3. Promote v2 → active badge flips with no redeploy.
4. **Evals** page → create a small dataset (2–3 items with expected outputs), then start a run
   comparing v1/gpt-4o-mini vs v2/claude-3-haiku.
5. Open the run results: accuracy, avg latency, total cost per side, plus the winner panel.

## 17:30 — Observability

- **Dashboard**: total requests, spend, cache hit rate, error rate cards; per-team table with
  p50/p95 latency bars and budget progress.
- **Traces**: filter by provider/status, expand a row to show request ID, tokens, latency/cost;
  enable auto-refresh while the agent demo generates traffic.

## 19:00 — Refund agent

1. **Refund Agent** page → click the suggestion “I want a refund for order ORD-001”.
2. Show the agent response, the gateway trace table (provider/model/latency/cost/cache per call),
   and the tool results panel (`get_order` → `check_refund_eligibility` → `process_refund`).
3. Orders table now shows refund `approved` for ORD-001.
4. Try ORD-003 (in transit) → eligibility tool reports not eligible; no refund processed.

## Wrap-up (30 seconds)

- One OpenAI-compatible endpoint in front of every provider; teams onboard with a key in seconds.
- Resilience, budgets, caching, and guardrails are platform behavior, not per-app code.
- Every request is traced and priced, and prompt changes ship without deploys.

---

## Backup plans

- **Provider outage**: switch policy/chaos demos are unaffected — chaos header simulates failure locally.
- **No provider credits**: routing/fallback still demonstrable via chaos + breaker states;
  cache-hit demo works if one real call succeeded once; agent page falls back to demo data.
- **Frontend down**: every demo above has a curl equivalent; Swagger covers the same endpoints.
