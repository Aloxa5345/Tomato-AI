"""
Eval runner — polls for pending EvalRuns and executes them.
Runs as a separate background service.
"""
import asyncio
import os
import uuid
import time
import json
from datetime import datetime, timezone

import httpx
import structlog
from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

logger = structlog.get_logger()

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://tomato:tomatosecret@localhost:5432/tomatoai")
GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://gateway:8000")

engine = create_async_engine(DATABASE_URL, pool_size=3)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def run_pending():
    async with SessionLocal() as db:
        result = await db.execute(
            text("SELECT id FROM eval_runs WHERE status = 'pending' LIMIT 5")
        )
        pending = result.fetchall()
        for row in pending:
            asyncio.create_task(execute_run(str(row.id)))


async def execute_run(run_id: str):
    async with SessionLocal() as db:
        result = await db.execute(
            text("""
                SELECT er.*, pa.content AS prompt_a_content, pb.content AS prompt_b_content,
                       pa.name AS prompt_a_name, pb.name AS prompt_b_name,
                       ed.items AS dataset_items,
                       ak.key_hash
                FROM eval_runs er
                JOIN prompts pa ON pa.id = er.prompt_a_id
                JOIN prompts pb ON pb.id = er.prompt_b_id
                JOIN eval_datasets ed ON ed.id = er.dataset_id
                LEFT JOIN api_keys ak ON ak.is_active = true
                WHERE er.id = :id
                LIMIT 1
            """),
            {"id": run_id},
        )
        run = result.fetchone()
        if not run:
            return

        await db.execute(
            text("UPDATE eval_runs SET status = 'running' WHERE id = :id"),
            {"id": run_id},
        )
        await db.commit()

        items = run.dataset_items if isinstance(run.dataset_items, list) else json.loads(run.dataset_items)
        # We need a valid API key — use the key_hash is not usable directly;
        # for eval runner we use a special env-var key
        api_key = os.environ.get("EVAL_API_KEY", "")

        results_a = await _run_combo(run.prompt_a_content, run.model_a, items, api_key)
        results_b = await _run_combo(run.prompt_b_content, run.model_b, items, api_key)

        def _summarize(results):
            latencies = [r["latency_ms"] for r in results if "latency_ms" in r]
            costs = [float(r.get("cost_inr", 0)) for r in results]
            accurates = [r["accurate"] for r in results if r.get("accurate") is not None]
            return {
                "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
                "total_cost_inr": round(sum(costs), 6),
                "accuracy": round(sum(accurates) / len(accurates), 4) if accurates else None,
                "items": results,
            }

        sa = _summarize(results_a)
        sb = _summarize(results_b)
        comparison = {
            "winner_latency": "a" if (sa["avg_latency_ms"] or 999) < (sb["avg_latency_ms"] or 999) else "b",
            "winner_cost": "a" if sa["total_cost_inr"] < sb["total_cost_inr"] else "b",
            "winner_accuracy": "a" if (sa["accuracy"] or 0) >= (sb["accuracy"] or 0) else "b",
        }

        await db.execute(
            text("""
                UPDATE eval_runs
                SET status = 'completed', results = :results, completed_at = :now
                WHERE id = :id
            """),
            {
                "results": json.dumps({"prompt_a": sa, "prompt_b": sb, "comparison": comparison}),
                "now": datetime.now(timezone.utc).isoformat(),
                "id": run_id,
            },
        )
        await db.commit()
        logger.info("eval_run_completed", run_id=run_id)


async def _run_combo(prompt_content: str, model: str, items: list, api_key: str) -> list:
    results = []
    async with httpx.AsyncClient(timeout=60, base_url=GATEWAY_URL) as client:
        for item in items:
            messages = [
                {"role": "system", "content": prompt_content},
                {"role": "user", "content": item["input"]},
            ]
            t0 = time.monotonic()
            try:
                resp = await client.post(
                    "/v1/chat/completions",
                    json={"model": model, "messages": messages},
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                latency_ms = int((time.monotonic() - t0) * 1000)
                data = resp.json()
                output = data["choices"][0]["message"]["content"]
                expected = item.get("expected_output")
                accurate = (output.strip() == expected.strip()) if expected else None
                results.append({
                    "input": item["input"], "output": output,
                    "latency_ms": latency_ms, "cost_inr": data.get("cost_inr", 0),
                    "accurate": accurate,
                })
            except Exception as e:
                results.append({"input": item["input"], "error": str(e)})
    return results


async def main():
    logger.info("eval_runner_started")
    while True:
        try:
            await run_pending()
        except Exception as e:
            logger.error("eval_runner_error", error=str(e))
        await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(main())
