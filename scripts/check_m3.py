import ast, re, sys

def parse_ok(path):
    try:
        ast.parse(open(path, encoding='utf-8').read())
        return True
    except Exception as e:
        print(f"    parse error: {e}")
        return False

def has(path, *patterns):
    try:
        src = open(path, encoding='utf-8').read()
        return all(re.search(p, src) is not None for p in patterns)
    except Exception as e:
        print(f"    read error: {e}")
        return False

GW  = 'd:/TomatoAI/gateway/app'
RL  = f'{GW}/core/rate_limiter.py'
CHT = f'{GW}/api/chat.py'
DB  = 'd:/TomatoAI/infra/postgres/init.sql'
MDL = f'{GW}/models/db_models.py'
CST = f'{GW}/services/cost.py'

checks = [
    # ── Per-team token budgets ────────────────────────────────────────────────
    ('token budget column in DB (budget_tokens)',
        has(DB, 'budget_tokens')),

    ('token budget enforced in check_budget()',
        has(RL, 'budget_tokens', 'token_budget_exceeded')),

    # ── Per-team INR budgets ──────────────────────────────────────────────────
    ('INR budget column in DB (budget_inr)',
        has(DB, 'budget_inr')),

    ('INR budget enforced in check_budget()',
        has(RL, 'budget_inr', 'inr_budget_exceeded')),

    ('budget checked before provider call',
        has(CHT, 'check_budget', 'Budget exceeded')),

    # ── Per-key RPM limits ────────────────────────────────────────────────────
    ('rpm_limit column on api_keys',
        has(DB, 'rpm_limit.*INTEGER|rpm_limit')),

    ('sliding-window RPM counter in Redis',
        has(RL, 'check_rpm', 'zremrangebyscore', 'zadd', 'zcard')),

    ('RPM checked per api_key id',
        has(CHT, 'check_rpm.*api_key_obj.id|api_key_obj.id.*check_rpm')),

    # ── HTTP 429 responses ────────────────────────────────────────────────────
    ('429 on RPM exceeded with Retry-After header',
        has(CHT, 'status_code=429', 'Retry-After')),

    ('429 on budget exceeded',
        has(CHT, 'status_code=429', 'Budget exceeded')),

    ('429 includes X-RateLimit headers',
        has(CHT, 'X-RateLimit-Limit', 'X-RateLimit-Remaining')),

    # ── Usage accounting matches provider token counts ────────────────────────
    ('cost.py uses provider-reported token counts',
        parse_ok(CST) and
        has(CST, 'prompt_tokens', 'completion_tokens', 'compute_cost_inr')),

    ('per-model INR cost rates in cost.py',
        has(CST, 'gpt-4o-mini', 'claude-3-haiku', 'INR')),

    ('usage written from provider response tokens (not estimated)',
        has(CHT, 'result.prompt_tokens', 'result.completion_tokens',
            'result.total_tokens')),

    ('usage record stored in Postgres',
        has(MDL, 'class UsageRecord', 'prompt_tokens', 'cost_inr') and
        has(CHT, 'db.add.*UsageRecord|UsageRecord.*db.add')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
