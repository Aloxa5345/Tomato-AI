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

GW = 'd:/TomatoAI/gateway/app'

checks = [
    ('1. Prompt registry (DB table)',
        has('d:/TomatoAI/infra/postgres/init.sql',
            'CREATE TABLE IF NOT EXISTS prompts',
            'name.*TEXT', 'version.*INTEGER')),

    ('2. Versioned prompts (save + list)',
        parse_ok(f'{GW}/api/prompts.py') and
        has(f'{GW}/api/prompts.py',
            'version', 'next_version', 'POST.*prompts|router.post')),

    ('3. Prompt variables',
        has(f'{GW}/api/prompts.py', 'variables') and
        has('d:/TomatoAI/infra/postgres/init.sql', 'variables.*TEXT\[\]|variables.*ARRAY')),

    ('4. Eval datasets',
        has('d:/TomatoAI/infra/postgres/init.sql',
            'CREATE TABLE IF NOT EXISTS eval_datasets',
            'items.*JSONB') and
        has(f'{GW}/api/evals.py', 'create_dataset', 'DatasetItem')),

    ('5. Compare prompt V1 vs V2',
        has(f'{GW}/api/evals.py',
            'prompt_a', 'prompt_b', 'prompt_a_version', 'prompt_b_version')),

    ('6. Test two different models',
        has(f'{GW}/api/evals.py',
            'model_a', 'model_b')),

    ('7. Compare accuracy, latency and cost',
        has(f'{GW}/api/evals.py',
            'avg_latency_ms', 'total_cost_inr', 'accuracy', 'winner')),

    ('8. Promote without deployment',
        has(f'{GW}/api/prompts.py',
            'promote', 'is_active.*True|is_active = True',
            'without.*deploy|no.*deploy|Promote')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
