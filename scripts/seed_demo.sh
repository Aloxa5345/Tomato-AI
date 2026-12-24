#!/usr/bin/env bash
# Seed demo data for the walkthrough.
# Run after: docker compose up -d
# Usage: bash scripts/seed_demo.sh

set -e
GW="${GATEWAY_URL:-http://localhost:8000}"
CP="${CP_URL:-http://localhost:8001}"
ADMIN_KEY="${ADMIN_API_KEY:-tomato-admin-secret}"

echo "=== Creating demo teams via eval hook ==="

# Team 1 — search team (cheapest routing)
SEARCH=$(curl -sf -X POST "$GW/api/eval/team" \
  -H "Content-Type: application/json" \
  -d '{"name":"search-team","rpm":30,"budget_inr":200,"routing_policy":"cheapest"}')
SEARCH_KEY=$(echo $SEARCH | python3 -c "import sys,json; print(json.load(sys.stdin)['api_key'])")
echo "search-team key: $SEARCH_KEY"

# Team 2 — support team (best quality routing, blocked topic)
SUPPORT=$(curl -sf -X POST "$GW/api/eval/team" \
  -H "Content-Type: application/json" \
  -d '{"name":"support-team","rpm":60,"budget_inr":500,"routing_policy":"best_quality","blocked_topics":["violence","adult"]}')
SUPPORT_KEY=$(echo $SUPPORT | python3 -c "import sys,json; print(json.load(sys.stdin)['api_key'])")
echo "support-team key: $SUPPORT_KEY"

echo ""
echo "=== Creating demo prompts ==="

# Prompt v1
curl -sf -X POST "$GW/api/prompts" \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"refund-classifier\",\"content\":\"Classify the customer refund request as: APPROVE, REJECT, or ESCALATE.\",\"variables\":[]}" > /dev/null
echo "Created refund-classifier v1"

# Prompt v2
curl -sf -X POST "$GW/api/prompts" \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"refund-classifier\",\"content\":\"You are a helpful refund agent. Classify the customer request as APPROVE (eligible), REJECT (not eligible), or ESCALATE (needs human review). Explain briefly.\",\"variables\":[]}" > /dev/null
echo "Created refund-classifier v2"

# Promote v1 as active
curl -sf -X POST "$GW/api/prompts/refund-classifier/promote" \
  -H "Content-Type: application/json" \
  -d '{"version":1}' > /dev/null
echo "Promoted refund-classifier v1"

echo ""
echo "=== Verifying providers ==="
curl -sf "$GW/api/eval/providers" | python3 -m json.tool

echo ""
echo "=== Making a test request ==="
curl -sf -X POST "$GW/v1/chat/completions" \
  -H "Authorization: Bearer $SEARCH_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"What is 2+2?"}]}' | python3 -m json.tool

echo ""
echo "=== Testing chaos fallback ==="
curl -sf -X POST "$GW/v1/chat/completions" \
  -H "Authorization: Bearer $SEARCH_KEY" \
  -H "X-Tomato-Chaos: fail-provider=openai" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Hello from chaos test"}]}' | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'Provider used: {d.get(\"provider\",\"?\")} | Fallback: {d.get(\"fallback_used\",\"?\")}')"

echo ""
echo "=== Testing PII redaction ==="
curl -sf -X POST "$GW/v1/chat/completions" \
  -H "Authorization: Bearer $SEARCH_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"My phone is 9876543210 and email is test@example.com"}]}' > /dev/null
echo "PII test sent — check traces for redacted content"

echo ""
echo "✅ Demo seed complete."
echo "   Dashboard:    http://localhost:3000"
echo "   Gateway docs: http://localhost:8000/docs"
echo "   Agent API:    http://localhost:8002/docs"
echo ""
echo "   SEARCH_KEY=$SEARCH_KEY"
echo "   SUPPORT_KEY=$SUPPORT_KEY"
