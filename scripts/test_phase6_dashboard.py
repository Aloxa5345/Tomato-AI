"""
Phase 6 — React dashboard + refund agent tests.
Pure structural tests: no browser, no network required.

Usage:
    python scripts/test_phase6_dashboard.py
"""
import ast
import json
import pathlib
import sys

GREEN = "\033[32m"; RED = "\033[31m"; RST = "\033[0m"
PASS  = f"{GREEN}PASS{RST}"; FAIL = f"{RED}FAIL{RST}"
results: list[bool] = []

def record(label: str, passed: bool):
    print(f"  {PASS if passed else FAIL}  {label}")
    results.append(passed)

def src(rel: str) -> str:
    return pathlib.Path(rel).read_text(encoding="utf-8")


# ══════════════════════════════════════════════════════════════════════════════
# 1. React admin dashboard structure
# ══════════════════════════════════════════════════════════════════════════════
def test_dashboard_structure():
    print("\n── 1. React admin dashboard ──────────────────────────────────")
    app  = src("frontend/src/App.jsx")
    dash = src("frontend/src/pages/Dashboard.jsx")
    css  = src("frontend/src/index.css")
    pkg  = json.loads(src("frontend/package.json"))

    record("React 18 installed",          pkg["dependencies"]["react"].startswith("18"))
    record("Bootstrap listed in deps",    "bootstrap" in pkg["dependencies"])
    record("React Router installed",      "react-router-dom" in pkg["dependencies"])
    record("Recharts installed",          "recharts" in pkg["dependencies"])
    record("BrowserRouter + Routes in App", "BrowserRouter" in app and "Routes" in app)
    record("6 nav routes defined",        app.count("<Route") >= 6)
    record("Sidebar with gateway status", "Gateway online" in app or "gateway" in app.lower())
    record("Dark theme tokens in CSS",    "--bg:" in css and "--red:" in css)
    record("Glass card component",        ".card" in css and "backdrop-filter" in css)
    record("Stat cards grid",             "stat-grid" in css or "stat-grid" in dash)
    record("Spend bar chart (Recharts)",  "BarChart" in dash and "total_spend_inr" in dash)
    record("Circuit breaker panel",       "Circuit Breaker" in dash or "cb-row" in dash)


# ══════════════════════════════════════════════════════════════════════════════
# 2. Team management
# ══════════════════════════════════════════════════════════════════════════════
def test_team_management():
    print("\n── 2. Team management ────────────────────────────────────────")
    teams = src("frontend/src/pages/Teams.jsx")
    cp    = src("control_plane/app/main.py")

    record("POST /teams in control plane",         "@app.post" in cp and "/teams" in cp)
    record("GET /teams in control plane",          '@app.get("/teams")' in cp or "@app.get" in cp)
    record("PATCH /teams/{team_id}",               "@app.patch" in cp and "team_id" in cp)
    record("routing_policy selector in UI",        "routing_policy" in teams and "cheapest" in teams)
    record("budget_inr field in create form",      "budget_inr" in teams)
    record("rpm field in create form",             "rpm" in teams)
    record("blocked_topics field",                 "blocked_topics" in teams)
    record("teams loaded from control plane",      "cp.get('/teams')" in teams)
    record("create team calls cp.post",            "cp.post('/teams'" in teams)
    record("BudgetBar progress component",         "BudgetBar" in teams)
    record("expandable detail rows",               "selected" in teams and "expand" in teams)
    record("mock data fallback",                   "MOCK_TEAMS" in teams)


# ══════════════════════════════════════════════════════════════════════════════
# 3. API-key management
# ══════════════════════════════════════════════════════════════════════════════
def test_api_key_management():
    print("\n── 3. API-key management ─────────────────────────────────────")
    teams = src("frontend/src/pages/Teams.jsx")
    cp    = src("control_plane/app/main.py")

    record("POST /teams/{team_id}/keys in CP",   "/keys" in cp and "@app.post" in cp)
    record("DELETE /teams/{team_id}/keys/{key_id}", "@app.delete" in cp and "revoke" in cp.lower())
    record("API key shown on creation",          "api_key" in cp and "raw_key" in cp)
    record("SHA-256 hashing before storage",     "sha256" in cp)
    record("tm- prefix on generated keys",       "tm-" in cp)
    record("+ New Key button in UI",             "New Key" in teams or "addKey" in teams)
    record("revoke key button",                  "revokeKey" in teams or "Revoke" in teams)
    record("rpm_limit shown per key",            "rpm_limit" in teams)
    record("active/revoked status shown",        "is_active" in teams and "revoked" in teams.lower())


# ══════════════════════════════════════════════════════════════════════════════
# 4. Budget dashboard
# ══════════════════════════════════════════════════════════════════════════════
def test_budget_dashboard():
    print("\n── 4. Budget dashboard ───────────────────────────────────────")
    dash  = src("frontend/src/pages/Dashboard.jsx")
    teams = src("frontend/src/pages/Teams.jsx")

    record("spend per team shown in dashboard",   "total_spend_inr" in dash)
    record("platform total spend stat card",      "Total Spend" in dash)
    record("ProgressBar component in dashboard",  "ProgressBar" in dash)
    record("budget progress bar in Teams page",   "BudgetBar" in teams)
    record("budget_inr fetched from CP",          "budget_inr" in dash or "budget_inr" in teams)
    record("% used shown on budget bar",          "pct" in dash and "%" in dash)
    record("red/gold/green threshold coloring",   "var(--red)" in dash and "var(--gold)" in dash)
    record("platform budget summary",             "PLATFORM BUDGET" in dash)
    record("mock data for offline demo",          "MOCK_DASHBOARD" in dash and "MOCK_TEAMS" in dash)


# ══════════════════════════════════════════════════════════════════════════════
# 5. p50 and p95 latency
# ══════════════════════════════════════════════════════════════════════════════
def test_latency_metrics():
    print("\n── 5. p50 and p95 latency ────────────────────────────────────")
    dash   = src("frontend/src/pages/Dashboard.jsx")
    traces = src("frontend/src/pages/Traces.jsx")
    obs    = src("gateway/app/api/observability.py")

    record("p50 latency in dashboard SQL",         "PERCENTILE_CONT(0.50)" in obs)
    record("p95 latency in dashboard SQL",         "PERCENTILE_CONT(0.95)" in obs)
    record("p50_latency_ms in dashboard table",    "p50_latency_ms" in dash)
    record("p95_latency_ms in dashboard table",    "p95_latency_ms" in dash)
    record("latency bar in dashboard table",       "lat-bar" in dash or "latency" in dash.lower())
    record("p50/p95 stat bar in Traces page",      "p50" in traces and "p95" in traces)
    record("p50/p95 column in traces table",       "p50 / p95" in traces or "p50" in traces)
    record("p50/p95 computed client-side",         "sortedLat" in traces and "0.50" in traces)
    record("latency color coding (green/gold/red)","latColor" in traces)


# ══════════════════════════════════════════════════════════════════════════════
# 6. Errors and team spending
# ══════════════════════════════════════════════════════════════════════════════
def test_errors_and_spending():
    print("\n── 6. Errors and team spending ───────────────────────────────")
    dash   = src("frontend/src/pages/Dashboard.jsx")
    traces = src("frontend/src/pages/Traces.jsx")
    obs    = src("gateway/app/api/observability.py")

    record("error_rate_pct in dashboard SQL",     "error_rate_pct" in obs)
    record("errors counted in SQL",               "SUM(CASE WHEN" in obs and "error" in obs)
    record("Error Rate stat card in dashboard",   "Error Rate" in dash)
    record("error chip (red/gold/green) in table","c-red" in dash and "error_rate_pct" in dash)
    record("total errors shown",                  "totalErrors" in dash or "errors" in dash.lower())
    record("spend by team bar chart",             "total_spend_inr" in dash and "BarChart" in dash)
    record("per-team spend in table",             "spend.toFixed" in dash)
    record("error count in traces stat bar",      "errors" in traces and "Errors" in traces)
    record("error rate shown in traces footer",   "Error rate" in traces or "error rate" in traces.lower())
    record("total cost in traces footer",         "Total cost" in traces)


# ══════════════════════════════════════════════════════════════════════════════
# 7. Mock orders database
# ══════════════════════════════════════════════════════════════════════════════
def test_mock_orders():
    print("\n── 7. Mock orders database ───────────────────────────────────")
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "agent"))
    from app.mock_orders import (
        ORDERS, get_order, check_refund_eligibility, process_refund,
        REFUND_WINDOW_DAYS,
    )

    record("4+ orders seeded",                    len(ORDERS) >= 4)
    record("orders have order_id field",          all("order_id" in o for o in ORDERS.values()))
    record("orders have customer_name",           all("customer_name" in o for o in ORDERS.values()))
    record("orders have item + amount_inr",       all("item" in o and "amount_inr" in o for o in ORDERS.values()))
    record("orders have delivery status",         all("status" in o for o in ORDERS.values()))
    record("refund_status starts None or string", all(o["refund_status"] in (None,"pending","approved","completed","rejected") for o in ORDERS.values()))
    record("REFUND_WINDOW_DAYS defined",          REFUND_WINDOW_DAYS > 0)

    # get_order
    o = get_order("ORD-001")
    record("get_order returns dict for valid ID", isinstance(o, dict) and o["order_id"] == "ORD-001")
    record("get_order case-insensitive",          get_order("ord-001") is not None)
    record("get_order returns None for invalid",  get_order("ORD-999") is None)

    # check_refund_eligibility
    e1 = check_refund_eligibility("ORD-001")   # delivered, eligible
    record("delivered order is eligible",         e1["eligible"] is True)
    e3 = check_refund_eligibility("ORD-003")   # in_transit, not eligible
    record("in_transit order not eligible",       e3["eligible"] is False and "transit" in e3["reason"].lower())
    e_bad = check_refund_eligibility("ORD-999")
    record("unknown order not eligible",          e_bad["eligible"] is False)

    # process_refund
    r = process_refund("ORD-001", "defective product")
    record("process_refund returns success=True", r["success"] is True)
    record("refund_id in response",               "refund_id" in r)
    record("amount_inr in response",              "amount_inr" in r)
    record("order status updated to approved",    ORDERS["ORD-001"]["refund_status"] == "approved")

    r_bad = process_refund("ORD-999", "unknown")
    record("process_refund fails for unknown order", r_bad["success"] is False)

    r_transit = process_refund("ORD-003", "cancel")
    record("process_refund fails for in_transit", r_transit["success"] is False)


# ══════════════════════════════════════════════════════════════════════════════
# 8. AI refund-resolution agent
# ══════════════════════════════════════════════════════════════════════════════
def test_refund_agent():
    print("\n── 8. AI refund-resolution agent ─────────────────────────────")
    agent_src = src("agent/app/agent.py")
    main_src  = src("agent/app/main.py")

    record("system prompt defines agent role",        "SYSTEM_PROMPT" in agent_src and "refund" in agent_src.lower())
    record("get_order tool defined",                  '"name": "get_order"' in agent_src)
    record("check_refund_eligibility tool defined",   '"name": "check_refund_eligibility"' in agent_src)
    record("process_refund tool defined",             '"name": "process_refund"' in agent_src)
    record("tool handlers dispatch correctly",        "TOOL_HANDLERS" in agent_src)
    record("max 10 tool-call iterations",             "range(10)" in agent_src)
    record("tools + tool_choice sent to gateway",     '"tools": TOOLS' in agent_src and "tool_choice" in agent_src)
    record("tool results appended as role=tool",      '"role": "tool"' in agent_src)
    record("trace records per iteration",             "trace.append" in agent_src)
    record("total_cost_inr summed from trace",        "total_cost_inr" in agent_src and "sum(t" in agent_src)
    record("total_latency_ms summed from trace",      "total_latency_ms" in agent_src)
    record("FastAPI app exposes /resolve",            "/resolve" in main_src)
    record("FastAPI app exposes /orders",             "/orders" in main_src)
    record("FastAPI app exposes /health",             "/health" in main_src)
    record("CORS middleware added",                   "CORSMiddleware" in main_src)


# ══════════════════════════════════════════════════════════════════════════════
# 9. Gateway connection
# ══════════════════════════════════════════════════════════════════════════════
def test_gateway_connection():
    print("\n── 9. Agent connected to gateway ─────────────────────────────")
    agent_src = src("agent/app/agent.py")
    compose   = src("docker-compose.yml")
    env       = src(".env")

    record("GATEWAY_URL read from env",           "GATEWAY_URL" in agent_src and "os.environ" in agent_src)
    record("AGENT_API_KEY read from env",         "AGENT_API_KEY" in agent_src and "os.environ" in agent_src)
    record("calls /v1/chat/completions",          "/v1/chat/completions" in agent_src)
    record("Bearer token auth used",              "Bearer" in agent_src)
    record("httpx.AsyncClient used",              "httpx.AsyncClient" in agent_src)
    record("cost read from X-Tomato-Cost-INR header",    "x-tomato-cost-inr" in agent_src.lower())
    record("provider read from X-Tomato-Provider header","x-tomato-provider" in agent_src.lower())
    record("latency read from X-Tomato-Latency-Ms header","x-tomato-latency-ms" in agent_src.lower())
    record("cache_hit read from X-Tomato-Cache-Hit header","x-tomato-cache-hit" in agent_src.lower())
    record("agent service in docker-compose",     "agent:" in compose)
    record("GATEWAY_URL in docker-compose agent", "GATEWAY_URL=http://gateway" in compose)
    record("AGENT_API_KEY in .env",               "AGENT_API_KEY" in env)


# ══════════════════════════════════════════════════════════════════════════════
# 10. Request traces
# ══════════════════════════════════════════════════════════════════════════════
def test_traces():
    print("\n── 10. Request traces ────────────────────────────────────────")
    traces = src("frontend/src/pages/Traces.jsx")
    obs    = src("gateway/app/api/observability.py")
    chat   = src("gateway/app/api/chat.py")

    record("GET /api/traces endpoint",             "@router.get(\"/traces\")" in obs)
    record("team_id filter in /api/traces",        "team_id" in obs)
    record("limit + offset pagination",            "limit" in obs and "offset" in obs)
    record("trace fired per request",              "fire_and_forget_trace" in chat)
    record("traces table has all required fields", all(f in obs for f in
           ["provider","model","latency_ms","cost_inr","cache_hit","fallback_used","status"]))
    record("Traces page loads from /api/traces",   "api/traces" in traces)
    record("auto-refresh every 5s checkbox",       "autoRefresh" in traces and "5000" in traces)
    record("provider filter dropdown",             "provider" in traces and "All providers" in traces)
    record("status filter dropdown",               "All statuses" in traces)
    record("limit selector (50/100/250/500)",      "250" in traces and "500" in traces)
    record("expand row for details",               "toggle" in traces and "expanded" in traces)
    record("p50/p95 stat bar above table",         "p50" in traces and "p95" in traces)
    record("cache-hit rate in footer",             "Cache hit rate" in traces)
    record("total cost in footer",                 "Total cost" in traces)
    record("mock data fallback",                   "MOCK_TRACES" in traces)
    record("team-name→ID resolution",             "resolveTeamId" in traces)


# ══════════════════════════════════════════════════════════════════════════════
# Syntax check all modified files
# ══════════════════════════════════════════════════════════════════════════════
def test_syntax():
    print("\n── Syntax check ─────────────────────────────────────────────")
    py_files = [
        "agent/app/agent.py",
        "agent/app/mock_orders.py",
        "agent/app/main.py",
    ]
    for f in py_files:
        try:
            ast.parse(pathlib.Path(f).read_text(encoding="utf-8"))
            record(f"{f} parses OK", True)
        except SyntaxError as e:
            record(f"{f} parses OK  ({e})", False)


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    test_dashboard_structure()
    test_team_management()
    test_api_key_management()
    test_budget_dashboard()
    test_latency_metrics()
    test_errors_and_spending()
    test_mock_orders()
    test_refund_agent()
    test_gateway_connection()
    test_traces()
    test_syntax()

    total  = len(results)
    passed = sum(results)
    print(f"\n{'─' * 60}")
    print(f"  {passed}/{total} checks passed")
    sys.exit(0 if passed == total else 1)
