"""
Control Plane — admin API for teams, keys, budgets, routing policies.
Protected by ADMIN_API_KEY header.
"""
import hashlib
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db, AsyncSessionLocal


async def _wait_for_db():
    for attempt in range(20):
        try:
            async with AsyncSessionLocal() as s:
                await s.execute(text("SELECT 1"))
            return
        except Exception:
            time.sleep(2)
    raise RuntimeError("Database never became ready")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _wait_for_db()
    yield


app = FastAPI(title="Tomato Control Plane", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


def _auth(x_admin_key: str = Header(default="")):
    if x_admin_key != settings.admin_api_key:
        raise HTTPException(status_code=403, detail="Invalid admin key")


# ── Teams ─────────────────────────────────────────────────────────────────────

class TeamCreate(BaseModel):
    name: str
    routing_policy: str = "cheapest"
    budget_inr: Optional[float] = None
    budget_tokens: Optional[int] = None
    blocked_topics: Optional[list[str]] = []
    rpm: Optional[int] = 60


class TeamUpdate(BaseModel):
    routing_policy: Optional[str] = None
    budget_inr: Optional[float] = None
    budget_tokens: Optional[int] = None
    blocked_topics: Optional[list[str]] = None


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/teams", dependencies=[Depends(_auth)])
async def list_teams(db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("SELECT id, name, routing_policy, budget_inr, budget_tokens, blocked_topics, created_at FROM teams ORDER BY created_at DESC"))
    rows = result.mappings().all()
    return {"teams": [dict(r) for r in rows]}


@app.post("/teams", dependencies=[Depends(_auth)])
async def create_team(body: TeamCreate, db: AsyncSession = Depends(get_db)):
    team_id = str(uuid.uuid4())
    raw_key = "tm-" + secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()

    await db.execute(
        text("""
            INSERT INTO teams (id, name, routing_policy, budget_inr, budget_tokens, blocked_topics)
            VALUES (:id, :name, :rp, :bi, :bt, :topics)
        """),
        {"id": team_id, "name": body.name, "rp": body.routing_policy,
         "bi": body.budget_inr, "bt": body.budget_tokens, "topics": body.blocked_topics or []},
    )
    await db.execute(
        text("INSERT INTO api_keys (id, team_id, key_hash, rpm_limit) VALUES (:id, :tid, :kh, :rpm)"),
        {"id": str(uuid.uuid4()), "tid": team_id, "kh": key_hash, "rpm": body.rpm or 60},
    )
    await db.commit()
    return {"team_id": team_id, "api_key": raw_key}


@app.patch("/teams/{team_id}", dependencies=[Depends(_auth)])
async def update_team(team_id: str, body: TeamUpdate, db: AsyncSession = Depends(get_db)):
    updates = {}
    if body.routing_policy is not None:
        updates["routing_policy"] = body.routing_policy
    if body.budget_inr is not None:
        updates["budget_inr"] = body.budget_inr
    if body.budget_tokens is not None:
        updates["budget_tokens"] = body.budget_tokens
    if body.blocked_topics is not None:
        updates["blocked_topics"] = body.blocked_topics

    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update")

    set_clause = ", ".join(f"{k} = :{k}" for k in updates)
    updates["team_id"] = team_id
    await db.execute(text(f"UPDATE teams SET {set_clause} WHERE id = :team_id"), updates)
    await db.commit()
    return {"message": "updated"}


@app.get("/teams/{team_id}", dependencies=[Depends(_auth)])
async def get_team(team_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("SELECT id, name, routing_policy, budget_inr, budget_tokens, blocked_topics, created_at FROM teams WHERE id = :id"),
        {"id": team_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Team not found")
    return dict(row)


@app.get("/teams/{team_id}/usage", dependencies=[Depends(_auth)])
async def team_usage(team_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT provider, SUM(prompt_tokens) AS prompt_tokens,
                   SUM(completion_tokens) AS completion_tokens,
                   SUM(total_tokens) AS total_tokens,
                   SUM(cost_inr) AS cost_inr
            FROM usage_records
            WHERE team_id = :tid
            GROUP BY provider
        """),
        {"tid": team_id},
    )
    rows = result.mappings().all()
    return {"team_id": team_id, "usage_by_provider": [dict(r) for r in rows]}


@app.get("/teams/{team_id}/keys", dependencies=[Depends(_auth)])
async def list_keys(team_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("SELECT id, rpm_limit, is_active, created_at FROM api_keys WHERE team_id = :tid"),
        {"tid": team_id},
    )
    rows = result.mappings().all()
    return {"keys": [dict(r) for r in rows]}


@app.post("/teams/{team_id}/keys", dependencies=[Depends(_auth)])
async def create_key(team_id: str, db: AsyncSession = Depends(get_db)):
    """Generate a new API key for an existing team."""
    raw_key = "tm-" + secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    await db.execute(
        text("INSERT INTO api_keys (id, team_id, key_hash, rpm_limit) VALUES (:id, :tid, :kh, 60)"),
        {"id": str(uuid.uuid4()), "tid": team_id, "kh": key_hash},
    )
    await db.commit()
    return {"api_key": raw_key}


@app.delete("/teams/{team_id}/keys/{key_id}", dependencies=[Depends(_auth)])
async def revoke_key(team_id: str, key_id: str, db: AsyncSession = Depends(get_db)):
    await db.execute(
        text("UPDATE api_keys SET is_active = false WHERE id = :kid AND team_id = :tid"),
        {"kid": key_id, "tid": team_id},
    )
    await db.commit()
    return {"message": "key revoked"}
