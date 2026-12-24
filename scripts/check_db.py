"""
Check PostgreSQL connection and schema.
Reads DATABASE_URL from .env — works with any host (localhost or Docker).
"""
import asyncio
import os
import sys
from pathlib import Path

# Load .env
env_path = Path(__file__).parent.parent / ".env"
for line in env_path.read_text(encoding='utf-8').splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

# Try both localhost and Docker hostname
CANDIDATES = [
    os.environ.get("DATABASE_URL", ""),
    "postgresql://tomato:tomatosecret@localhost:5432/tomatoai",
    "postgresql://tomato:tomatosecret@127.0.0.1:5432/tomatoai",
]

REQUIRED_TABLES = [
    "teams", "api_keys", "usage_records", "traces",
    "prompts", "eval_datasets", "eval_runs",
    "cache_embeddings", "circuit_breaker_state",
]

REQUIRED_EXTENSIONS = ["vector", "uuid-ossp"]


async def check(dsn: str):
    import asyncpg
    # asyncpg uses postgresql://, not postgresql+asyncpg://
    dsn = dsn.replace("postgresql+asyncpg://", "postgresql://")
    if not dsn.startswith("postgresql://"):
        return None, "invalid DSN"

    try:
        conn = await asyncpg.connect(dsn, timeout=5)
    except Exception as e:
        return None, str(e)

    results = {}

    # Check extensions
    rows = await conn.fetch(
        "SELECT extname FROM pg_extension WHERE extname = ANY($1)",
        REQUIRED_EXTENSIONS
    )
    found_ext = {r["extname"] for r in rows}
    results["extensions"] = found_ext

    # Check tables
    rows = await conn.fetch(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
    )
    found_tables = {r["tablename"] for r in rows}
    results["tables"] = found_tables

    # Check vector column
    rows = await conn.fetch(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'cache_embeddings' AND udt_name = 'vector'"
    )
    results["vector_column"] = len(rows) > 0

    # Quick row counts
    counts = {}
    for t in ["teams", "api_keys"]:
        try:
            n = await conn.fetchval(f"SELECT COUNT(*) FROM {t}")
            counts[t] = n
        except Exception:
            counts[t] = "error"
    results["row_counts"] = counts

    await conn.close()
    return results, None


async def main():
    print("\n=== Tomato AI — PostgreSQL Check ===\n")

    results = None
    used_dsn = ""
    for dsn in CANDIDATES:
        if not dsn:
            continue
        r, err = await check(dsn)
        if r is not None:
            results = r
            used_dsn = dsn.replace("postgresql://", "postgresql+asyncpg://")
            break
        else:
            print(f"  SKIP  {dsn[:50]}...  ({err})")

    if results is None:
        print("\n  FAIL  Cannot connect to PostgreSQL on any candidate DSN")
        print("\n  Is PostgreSQL running?")
        print("  → If using Docker:  docker compose up -d postgres")
        print("  → If local install: check pg service is started")
        sys.exit(1)

    print(f"  OK    Connected: {used_dsn[:60]}\n")

    # Extensions
    for ext in REQUIRED_EXTENSIONS:
        ok = ext in results["extensions"]
        print(f"  {'OK  ' if ok else 'MISS'}  Extension: {ext}")

    print()

    # Tables
    missing_tables = []
    for t in REQUIRED_TABLES:
        ok = t in results["tables"]
        print(f"  {'OK  ' if ok else 'MISS'}  Table: {t}")
        if not ok:
            missing_tables.append(t)

    print()

    # Vector column
    ok = results["vector_column"]
    print(f"  {'OK  ' if ok else 'MISS'}  cache_embeddings.embedding  vector(1536)")

    # Row counts
    print(f"\n  teams:    {results['row_counts'].get('teams', '?')} rows")
    print(f"  api_keys: {results['row_counts'].get('api_keys', '?')} rows")

    if missing_tables:
        print(f"\n  Missing tables: {missing_tables}")
        print("  Run init.sql to create them:")
        print("  → docker compose up -d postgres")
        print("  → (init.sql runs automatically on first boot)")
        sys.exit(1)
    else:
        print("\n  ✓ All tables present — database ready\n")
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
