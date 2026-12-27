"""
Eval runner API.

POST /api/evals/datasets              — create eval dataset
GET  /api/evals/datasets              — list datasets
POST /api/evals/runs                  — create + trigger eval run
GET  /api/evals/runs/{run_id}         — get run status + results
"""
import uuid
import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from app.models.db_models import EvalDataset, EvalRun, Prompt

router = APIRouter(prefix="/api/evals", tags=["evals"])


class DatasetItem(BaseModel):
    input: str
    expected_output: Optional[str] = None


class CreateDatasetRequest(BaseModel):
    name: str
    items: list[DatasetItem]


class CreateRunRequest(BaseModel):
    name: str
    prompt_a_name: str
    prompt_a_version: int
    prompt_b_name: str
    prompt_b_version: int
    model_a: str
    model_b: str
    dataset_id: str
    gateway_api_key: str  # key used to call the gateway


@router.post("/datasets")
async def create_dataset(body: CreateDatasetRequest, db: AsyncSession = Depends(get_db)):
    ds = EvalDataset(name=body.name, items=[i.model_dump() for i in body.items])
    db.add(ds)
    await db.commit()
    await db.refresh(ds)
    return {"id": str(ds.id), "name": ds.name, "item_count": len(body.items)}


@router.get("/datasets")
async def list_datasets(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(EvalDataset))
    datasets = result.scalars().all()
    return {"datasets": [{"id": str(d.id), "name": d.name} for d in datasets]}


@router.post("/runs")
async def create_run(
    body: CreateRunRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    # Resolve prompt IDs
    async def _get_prompt(name, version):
        result = await db.execute(
            select(Prompt).where(Prompt.name == name, Prompt.version == version)
        )
        p = result.scalar_one_or_none()
        if not p:
            raise HTTPException(status_code=404, detail=f"Prompt {name} v{version} not found")
        return p

    prompt_a = await _get_prompt(body.prompt_a_name, body.prompt_a_version)
    prompt_b = await _get_prompt(body.prompt_b_name, body.prompt_b_version)

    run = EvalRun(
        name=body.name,
        prompt_a_id=prompt_a.id,
        prompt_b_id=prompt_b.id,
        model_a=body.model_a,
        model_b=body.model_b,
        dataset_id=uuid.UUID(body.dataset_id),
        status="pending",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    background_tasks.add_task(
        _run_eval, str(run.id), body.gateway_api_key,
        prompt_a.content, prompt_b.content,
        body.model_a, body.model_b, body.dataset_id,
    )
    return {"run_id": str(run.id), "status": "pending"}


@router.get("/runs/{run_id}")
async def get_run(run_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(EvalRun).where(EvalRun.id == uuid.UUID(run_id)))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return {
        "id": str(run.id), "name": run.name, "status": run.status,
        "results": run.results, "created_at": str(run.created_at),
        "completed_at": str(run.completed_at) if run.completed_at else None,
    }


async def _run_eval(
    run_id: str, api_key: str,
    prompt_a: str, prompt_b: str,
    model_a: str, model_b: str,
    dataset_id: str,
):
    """Background eval task: compare two prompt+model combos."""
    import httpx
    import time
    from app.config import settings
    from datetime import datetime, timezone

    async with AsyncSessionLocal() as db:
        # Mark running
        result = await db.execute(select(EvalRun).where(EvalRun.id == uuid.UUID(run_id)))
        run = result.scalar_one()
        run.status = "running"
        await db.commit()

        ds_result = await db.execute(select(EvalDataset).where(EvalDataset.id == uuid.UUID(dataset_id)))
        dataset = ds_result.scalar_one()

        results_a, results_b = [], []
        gateway = settings.gateway_url if hasattr(settings, 'gateway_url') else "http://gateway:8000"

        gateway = getattr(settings, "gateway_url", "http://gateway:8000")
        async with httpx.AsyncClient(timeout=60, base_url=gateway) as client:
            for item in dataset.items:
                for prompt_content, model, results_list in [
                    (prompt_a, model_a, results_a),
                    (prompt_b, model_b, results_b),
                ]:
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
                        # Cost is in a response header, not the body
                        cost = float(resp.headers.get("x-tomato-cost-inr", 0))
                        # Simple accuracy: exact match if expected_output provided
                        expected = item.get("expected_output")
                        accurate = (output.strip() == expected.strip()) if expected else None
                        results_list.append({
                            "input": item["input"],
                            "output": output,
                            "latency_ms": latency_ms,
                            "cost_inr": cost,
                            "accurate": accurate,
                        })
                    except Exception as e:
                        results_list.append({"input": item["input"], "error": str(e)})

        def _summarize(results):
            latencies = [r["latency_ms"] for r in results if "latency_ms" in r]
            costs = [r["cost_inr"] for r in results if "cost_inr" in r]
            accurates = [r["accurate"] for r in results if r.get("accurate") is not None]
            return {
                "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
                "total_cost_inr": round(sum(costs), 6),
                "accuracy": round(sum(accurates) / len(accurates), 4) if accurates else None,
                "items": results,
            }

        run.results = {
            "prompt_a": _summarize(results_a),
            "prompt_b": _summarize(results_b),
            "comparison": {
                "winner_latency": "a" if (results_a and results_b and
                    _summarize(results_a)["avg_latency_ms"] is not None and
                    _summarize(results_b)["avg_latency_ms"] is not None and
                    _summarize(results_a)["avg_latency_ms"] < _summarize(results_b)["avg_latency_ms"]) else "b",
                "winner_cost": "a" if _summarize(results_a)["total_cost_inr"] < _summarize(results_b)["total_cost_inr"] else "b",
                "winner_accuracy": (
                    "a" if (_summarize(results_a)["accuracy"] or 0) >= (_summarize(results_b)["accuracy"] or 0)
                    else "b"
                ) if (_summarize(results_a)["accuracy"] is not None or _summarize(results_b)["accuracy"] is not None)
                else None,
            }
        }
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        await db.commit()
