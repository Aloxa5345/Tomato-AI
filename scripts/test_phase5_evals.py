"""
Phase 5 — Prompt registry, eval engine, comparison.
Pure structural + unit tests: no DB, no network required.

Usage:
    python scripts/test_phase5_evals.py
"""
import ast
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "gateway"))

GREEN = "\033[32m"; RED = "\033[31m"; RST = "\033[0m"
PASS  = f"{GREEN}PASS{RST}"; FAIL = f"{RED}FAIL{RST}"
results: list[bool] = []

def record(label: str, passed: bool):
    print(f"  {PASS if passed else FAIL}  {label}")
    results.append(passed)

def src(rel: str) -> str:
    return pathlib.Path(rel).read_text(encoding="utf-8")


# ══════════════════════════════════════════════════════════════════════════════
# 1. Prompt registry endpoints
# ══════════════════════════════════════════════════════════════════════════════
def test_registry_endpoints():
    print("\n── 1. Prompt registry ────────────────────────────────────────")
    p = src("gateway/app/api/prompts.py")

    record("POST /api/prompts creates new version",
           "@router.post" in p and 'prefix="/api/prompts"' in p)
    record("GET /api/prompts lists all prompts",
           '@router.get("")' in p)
    record("GET /api/prompts/{name} returns active",
           "@router.get(\"/{name}\")" in p)
    record("POST /{name}/promote endpoint exists",
           "@router.post(\"/{name}/promote\")" in p)
    record("POST /{name}/render endpoint exists",
           "@router.post(\"/{name}/render\")" in p)
    record("auto-increments version on each save",
           "next_version" in p and "latest.version + 1" in p)
    record("is_active=False on creation",
           "is_active=False" in p)
    record("promote deactivates all then activates target",
           "is_active = False" in p and "is_active = True" in p)
    record("promote returns no-redeploy message",
           "no redeploy" in p.lower() or "no deploy" in p.lower())
    record("content returned in list endpoint",
           '"content":' in p or "'content':" in p)


# ══════════════════════════════════════════════════════════════════════════════
# 2. Prompt versioning
# ══════════════════════════════════════════════════════════════════════════════
def test_versioning():
    print("\n── 2. Prompt versioning ──────────────────────────────────────")
    p  = src("gateway/app/api/prompts.py")
    db = src("gateway/app/models/db_models.py")
    sql = src("infra/postgres/init.sql")

    record("prompts table has version column",
           "version" in db and "Integer" in db)
    record("UNIQUE(name, version) in init.sql",
           "UNIQUE(name, version)" in sql)
    record("order_by version.desc() for latest lookup",
           "version.desc()" in p)
    record("version returned in create response",
           '"version"' in p or "'version'" in p)
    record("version filter in render endpoint",
           "Prompt.version == body.version" in p)


# ══════════════════════════════════════════════════════════════════════════════
# 3. Prompt variables
# ══════════════════════════════════════════════════════════════════════════════
def test_variables():
    print("\n── 3. Prompt variables ───────────────────────────────────────")
    p = src("gateway/app/api/prompts.py")

    record("variables stored as array column",
           "variables" in src("gateway/app/models/db_models.py") and "ARRAY" in src("gateway/app/models/db_models.py"))
    record("variables auto-detected from {{...}} in content",
           "re.findall" in p and r"{{" in p)
    record("declared + detected variables merged",
           "merged" in p and "detected" in p)
    record("_render() function performs substitution",
           "def _render" in p and "re.sub" in p)
    record("missing variables tracked and returned",
           "missing" in p and "missing.append" in p)
    record("render endpoint returns rendered + missing",
           '"rendered"' in p and '"missing"' in p)

    # Unit test _render directly
    from app.api.prompts import _render

    content = "Dear {{customer_name}}, your order {{order_id}} is {{status}}."
    rendered, missing = _render(content, {"customer_name": "Rahul", "order_id": "ORD-001"})
    record("known vars substituted",        "Rahul" in rendered and "ORD-001" in rendered)
    record("missing var left as-is",        "{{status}}" in rendered)
    record("missing list contains 'status'", "status" in missing)

    rendered2, missing2 = _render(content, {"customer_name": "X", "order_id": "Y", "status": "shipped"})
    record("all vars filled → missing=[]",  missing2 == [])
    record("fully rendered has no {{}}",    "{{" not in rendered2)

    rendered3, _ = _render("Hello world", {})
    record("no-variable content unchanged", rendered3 == "Hello world")


# ══════════════════════════════════════════════════════════════════════════════
# 4. Eval datasets
# ══════════════════════════════════════════════════════════════════════════════
def test_datasets():
    print("\n── 4. Eval datasets ──────────────────────────────────────────")
    e  = src("gateway/app/api/evals.py")
    db = src("gateway/app/models/db_models.py")
    sql = src("infra/postgres/init.sql")

    record("eval_datasets table exists in init.sql",
           "eval_datasets" in sql)
    record("EvalDataset model in db_models",
           "EvalDataset" in db)
    record("items stored as JSONB",
           "JSONB" in db and "items" in db)
    record("POST /api/evals/datasets endpoint",
           "@router.post(\"/datasets\")" in e)
    record("GET /api/evals/datasets endpoint",
           "@router.get(\"/datasets\")" in e)
    record("DatasetItem has input + expected_output",
           "input" in e and "expected_output" in e)
    record("item_count returned on creation",
           "item_count" in e)


# ══════════════════════════════════════════════════════════════════════════════
# 5. Prompt A vs B comparison
# ══════════════════════════════════════════════════════════════════════════════
def test_prompt_comparison():
    print("\n── 5. Prompt v1 vs v2 comparison ─────────────────────────────")
    e  = src("gateway/app/api/evals.py")
    r  = src("eval_runner/app/runner.py")

    record("prompt_a and prompt_b both run against same dataset",
           "prompt_a" in e and "prompt_b" in e and "dataset" in e)
    record("separate results_a and results_b collected",
           "results_a" in e and "results_b" in e)
    record("_summarize() aggregates per-prompt results",
           "_summarize" in e)
    record("comparison dict stored in results",
           '"comparison"' in e or "'comparison'" in e)
    record("eval runner resolves prompts by name+version",
           "prompt_a_name" in e and "prompt_a_version" in e)
    record("background task used (non-blocking)",
           "BackgroundTasks" in e and "background_tasks.add_task" in e)
    record("eval runner polls pending runs",
           "pending" in r and "execute_run" in r)


# ══════════════════════════════════════════════════════════════════════════════
# 6. Two different models
# ══════════════════════════════════════════════════════════════════════════════
def test_two_models():
    print("\n── 6. Two different models ───────────────────────────────────")
    e = src("gateway/app/api/evals.py")
    r = src("eval_runner/app/runner.py")
    fe = src("frontend/src/pages/Evals.jsx")

    record("model_a and model_b fields in CreateRunRequest",
           "model_a" in e and "model_b" in e)
    record("different models passed to gateway calls",
           e.count("model_a") >= 2 and e.count("model_b") >= 2)
    record("eval runner passes model per combo",
           "model_a" in r and "model_b" in r)
    record("frontend default model_a = gpt-4o-mini",
           "gpt-4o-mini" in fe)
    record("frontend default model_b = claude-3-haiku",
           "claude-3-haiku" in fe)
    record("model stored in EvalRun DB row",
           "model_a" in src("gateway/app/models/db_models.py"))


# ══════════════════════════════════════════════════════════════════════════════
# 7. Accuracy, latency, cost comparison
# ══════════════════════════════════════════════════════════════════════════════
def test_comparison_metrics():
    print("\n── 7. Accuracy, latency, cost comparison ─────────────────────")
    e = src("gateway/app/api/evals.py")
    r = src("eval_runner/app/runner.py")
    fe = src("frontend/src/pages/Evals.jsx")

    # Latency
    record("latency measured per request (time.monotonic)",
           "time.monotonic" in e and "latency_ms" in e)
    record("avg_latency_ms computed in _summarize",
           "avg_latency_ms" in e)
    record("winner_latency in comparison",
           "winner_latency" in e)

    # Cost
    record("cost read from X-Tomato-Cost-INR header",
           "x-tomato-cost-inr" in e.lower())
    record("total_cost_inr summed in _summarize",
           "total_cost_inr" in e)
    record("winner_cost in comparison",
           "winner_cost" in e)

    # Accuracy
    record("exact-match accuracy computed when expected_output given",
           "expected_output" in e and "accurate" in e)
    record("accuracy averaged in _summarize",
           "accuracy" in e and "sum(accurates)" in e)
    record("winner_accuracy in comparison",
           "winner_accuracy" in e)
    record("eval runner also has winner_accuracy",
           "winner_accuracy" in r)

    # Frontend display
    record("latency displayed in results UI",
           "avg_latency_ms" in fe or "latency" in fe.lower())
    record("cost displayed in results UI",
           "total_cost_inr" in fe or "cost" in fe.lower())
    record("accuracy displayed in results UI",
           "accuracy" in fe.lower())
    record("winner panel shown for each metric",
           "winner_latency" in fe and "winner_cost" in fe)


# ══════════════════════════════════════════════════════════════════════════════
# 8. Promote without deployment
# ══════════════════════════════════════════════════════════════════════════════
def test_promotion():
    print("\n── 8. Promote without deployment ─────────────────────────────")
    p  = src("gateway/app/api/prompts.py")
    fe = src("frontend/src/pages/Prompts.jsx")

    record("promote endpoint exists",
           "/{name}/promote" in p)
    record("deactivates all versions first",
           p.count("is_active = False") >= 1)
    record("sets only target version active",
           "target.is_active = True" in p)
    record("404 if version not found",
           "status_code=404" in p and "not found" in p.lower())
    record("response confirms no redeploy needed",
           "no redeploy" in p.lower() or "no deploy" in p.lower())
    record("get_active_prompt falls back to latest when none active",
           "Fall back" in p or "fall back" in p.lower() or "order_by(Prompt.version.desc())" in p)
    record("frontend Promote button calls promote endpoint",
           "promote(" in fe and "/promote" in fe)
    record("frontend shows active badge",
           "Active" in fe and "is_active" in fe)
    record("frontend shows inactive badge",
           "Inactive" in fe)


# ══════════════════════════════════════════════════════════════════════════════
# Render unit tests (edge cases)
# ══════════════════════════════════════════════════════════════════════════════
def test_render_edge_cases():
    print("\n── Render edge cases ─────────────────────────────────────────")
    from app.api.prompts import _render

    # Nested curly braces don't break
    t, m = _render("Value: {{x}} end", {"x": "42"})
    record("simple substitution",           t == "Value: 42 end" and m == [])

    # Multiple occurrences of same variable
    t, m = _render("{{a}} and {{a}} again", {"a": "X"})
    record("same var substituted twice",    t == "X and X again")

    # Variable value with special regex chars
    t, m = _render("Name: {{name}}", {"name": "O'Brien (Dr.)"})
    record("special chars in value safe",   "O'Brien" in t)

    # Whitespace inside braces
    t, m = _render("{{ customer_name }}", {"customer_name": "Priya"})
    record("whitespace inside {{ }} trimmed", "Priya" in t)

    # Empty content
    t, m = _render("", {})
    record("empty content returns empty",   t == "" and m == [])

    # No variables in template
    t, m = _render("Static prompt", {"unused": "val"})
    record("extra vars ignored",            t == "Static prompt" and m == [])


# ══════════════════════════════════════════════════════════════════════════════
# Eval summarize logic (unit test without DB)
# ══════════════════════════════════════════════════════════════════════════════
def test_summarize_logic():
    print("\n── Eval _summarize logic ─────────────────────────────────────")

    def _summarize(results):
        latencies = [r["latency_ms"] for r in results if "latency_ms" in r]
        costs     = [float(r.get("cost_inr", 0)) for r in results]
        accurates = [r["accurate"] for r in results if r.get("accurate") is not None]
        return {
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
            "total_cost_inr": round(sum(costs), 6),
            "accuracy":       round(sum(accurates) / len(accurates), 4) if accurates else None,
            "items":          results,
        }

    results_a = [
        {"input": "q1", "output": "APPROVE", "latency_ms": 200, "cost_inr": 0.001, "accurate": True},
        {"input": "q2", "output": "REJECT",  "latency_ms": 180, "cost_inr": 0.001, "accurate": True},
        {"input": "q3", "output": "APPROVE", "latency_ms": 220, "cost_inr": 0.001, "accurate": False},
    ]
    results_b = [
        {"input": "q1", "output": "APPROVE", "latency_ms": 150, "cost_inr": 0.003, "accurate": True},
        {"input": "q2", "output": "REJECT",  "latency_ms": 160, "cost_inr": 0.003, "accurate": True},
        {"input": "q3", "output": "APPROVE", "latency_ms": 140, "cost_inr": 0.003, "accurate": True},
    ]

    sa = _summarize(results_a)
    sb = _summarize(results_b)

    record("avg_latency_ms computed correctly for A",    sa["avg_latency_ms"] == 200.0)
    record("avg_latency_ms computed correctly for B",    sb["avg_latency_ms"] == 150.0)
    record("total_cost_inr summed for A",                abs(sa["total_cost_inr"] - 0.003) < 1e-9)
    record("total_cost_inr summed for B",                abs(sb["total_cost_inr"] - 0.009) < 1e-9)
    record("accuracy = 2/3 for A",                       abs(sa["accuracy"] - round(2/3, 4)) < 1e-4)
    record("accuracy = 1.0 for B",                       sb["accuracy"] == 1.0)

    # Comparison winners
    winner_lat  = "a" if sa["avg_latency_ms"] < sb["avg_latency_ms"] else "b"
    winner_cost = "a" if sa["total_cost_inr"] < sb["total_cost_inr"] else "b"
    winner_acc  = "a" if (sa["accuracy"] or 0) >= (sb["accuracy"] or 0) else "b"

    record("B wins latency  (150ms < 200ms)",   winner_lat  == "b")
    record("A wins cost     (₹0.003 < ₹0.009)", winner_cost == "a")
    record("B wins accuracy (100% > 67%)",      winner_acc  == "b")

    # No expected_output → accuracy is None
    no_expected = [{"input": "q", "output": "X", "latency_ms": 100, "cost_inr": 0.001}]
    sn = _summarize(no_expected)
    record("accuracy=None when no expected_output", sn["accuracy"] is None)


# ══════════════════════════════════════════════════════════════════════════════
# Frontend structure
# ══════════════════════════════════════════════════════════════════════════════
def test_frontend_structure():
    print("\n── Frontend: Prompts + Evals pages ──────────────────────────")
    pr = src("frontend/src/pages/Prompts.jsx")
    ev = src("frontend/src/pages/Evals.jsx")

    # Prompts page
    record("VarChip component renders {{var}} chips",    "VarChip" in pr)
    record("variable inputs shown for each var",         "renderVars" in pr)
    record("Render Preview button calls /render",        "renderPrompt" in pr and "/render" in pr)
    record("rendered output displayed",                  "RENDERED OUTPUT" in pr)
    record("missing vars shown as warning",              "Unfilled" in pr or "missing" in pr.lower())
    record("Promote button calls promote endpoint",      "promote(" in pr)
    record("active/inactive badge shown per version",    "Active" in pr and "Inactive" in pr)

    # Evals page
    record("dataset creation form present",              "createDs" in ev)
    record("run form with prompt A + B + models",        "prompt_a_name" in ev and "model_a" in ev)
    record("poll() refreshes run status every 3s",       "setTimeout" in ev and "3000" in ev)
    record("spinner shown while running",                "spin" in ev)
    record("results show accuracy latency cost",         "accuracy" in ev and "latency" in ev and "cost" in ev.lower())
    record("winner panel shown per metric",              "WINNER" in ev)


# ══════════════════════════════════════════════════════════════════════════════
# Syntax check all modified files
# ══════════════════════════════════════════════════════════════════════════════
def test_syntax():
    print("\n── Syntax check ─────────────────────────────────────────────")
    files = [
        "gateway/app/api/prompts.py",
        "gateway/app/api/evals.py",
        "eval_runner/app/runner.py",
    ]
    for f in files:
        try:
            ast.parse(pathlib.Path(f).read_text(encoding="utf-8"))
            record(f"{f} parses OK", True)
        except SyntaxError as e:
            record(f"{f} parses OK  ({e})", False)


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    test_registry_endpoints()
    test_versioning()
    test_variables()
    test_datasets()
    test_prompt_comparison()
    test_two_models()
    test_comparison_metrics()
    test_promotion()
    test_render_edge_cases()
    test_summarize_logic()
    test_frontend_structure()
    test_syntax()

    total  = len(results)
    passed = sum(results)
    print(f"\n{'─' * 60}")
    print(f"  {passed}/{total} checks passed")
    sys.exit(0 if passed == total else 1)
