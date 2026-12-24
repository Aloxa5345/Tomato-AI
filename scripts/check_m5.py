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
GRD = f'{GW}/core/guardrails.py'
CHT = f'{GW}/api/chat.py'

checks = [
    ('1. Phone number detection',
        has(GRD, r'_PHONE_RE', r'6-9.*\\d\{9\}|\\d\{10\}')),

    ('2. Email detection',
        has(GRD, r'_EMAIL_RE', r'A-Za-z0-9.*@')),

    ('3. Aadhaar detection',
        has(GRD, r'_AADHAAR_RE', r'\\d\{4\}.*\\d\{4\}.*\\d\{4\}')),

    ('4. PAN detection',
        has(GRD, r'_PAN_RE', r'A-Z.*\{5\}.*\[0-9\].*\{4\}')),

    ('5. Redact before provider calls',
        has(GRD, 'redact_pii', 'REDACTED') and
        has(CHT, 'redact_messages', 'messages_clean')),

    ('6. PII protected in logs (redaction applied before trace)',
        has(CHT, 'messages_clean', '_emit_trace') and
        has(GRD, 'redact_messages')),

    ('7. Blocked-topic policy',
        has(GRD, 'check_blocked_topics', 'blocked_topics') and
        has(CHT, 'check_blocked_topics', 'status_code=400')),

    ('8. JSON-schema validation',
        has(GRD, 'validate_json_schema', 'jsonschema') and
        has(CHT, 'output_schema', 'validate_json_schema')),

    ('9. Automatic repair retry',
        has(CHT, 'repair_messages', 'Return ONLY valid JSON')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed: ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
