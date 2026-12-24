import sys, importlib.metadata
sys.path.insert(0, 'd:/TomatoAI/gateway')

checks = []

def try_import(label, module_name):
    try:
        mod = __import__(module_name.split('.')[0])
        try:
            ver = importlib.metadata.version(module_name.split('.')[0])
        except Exception:
            ver = getattr(mod, '__version__', 'installed')
        print(f'  OK    {label:<30} {ver}')
        checks.append(True)
    except ImportError as e:
        print(f'  FAIL  {label:<30} {e}')
        checks.append(False)

packages = [
    ('openai',            'openai'),
    ('anthropic',         'anthropic'),
    ('fastapi',           'fastapi'),
    ('sqlalchemy',        'sqlalchemy'),
    ('asyncpg',           'asyncpg'),
    ('redis.asyncio',     'redis'),
    ('pgvector',          'pgvector'),
    ('structlog',         'structlog'),
    ('pydantic_settings', 'pydantic_settings'),
    ('jsonschema',        'jsonschema'),
    ('tenacity',          'tenacity'),
    ('tiktoken',          'tiktoken'),
    ('numpy',             'numpy'),
    ('httpx',             'httpx'),
]

for label, module in packages:
    try_import(label, module)

# Extra: verify the async classes exist
print()
try:
    from openai import AsyncOpenAI
    print('  OK    openai.AsyncOpenAI               class available')
    checks.append(True)
except Exception as e:
    print(f'  FAIL  openai.AsyncOpenAI               {e}')
    checks.append(False)

try:
    from anthropic import AsyncAnthropic
    print('  OK    anthropic.AsyncAnthropic          class available')
    checks.append(True)
except Exception as e:
    print(f'  FAIL  anthropic.AsyncAnthropic          {e}')
    checks.append(False)

try:
    from pgvector.sqlalchemy import Vector
    print('  OK    pgvector.sqlalchemy.Vector        class available')
    checks.append(True)
except Exception as e:
    print(f'  FAIL  pgvector.sqlalchemy.Vector        {e}')
    checks.append(False)

passed = sum(checks)
total  = len(checks)
print(f'\n  {passed}/{total} checks passed')
sys.exit(0 if passed == total else 1)
