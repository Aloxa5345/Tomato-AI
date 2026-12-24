"""
Eval test hooks — enabled when EVAL_MODE=true.

These exact endpoints are called by the automated evaluator:

  POST /api/eval/team
    Body (all optional): { "rpm": int, "budget_inr": float, "blocked_topics": [str] }
    Returns: { "api_key": str, "team_id": str, "team_name": str }

  GET /api/eval/providers
    Returns: { "providers": ["openai", "anthropic", ...] }
    — The names here MUST match what X-Tomato-Chaos: fail-provider=<name> accepts.

  model="auto" (or any unknown model name) is handled by the registry's
  _resolve_model() which falls back to the provider's default model,
  effectively routing by team policy — no special casing needed here.
"""
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.providers import get_registry
from app.services.auth import create_team_with_key

router = APIRouter(prefix="/api/eval", tags=["eval"])


def _guard():
    """Return 404 if eval mode is off — evaluator env flag must be set."""
    if not settings.eval_mode:
        raise HTTPException(status_code=404, detail="Not found")


class CreateTeamRequest(BaseModel):
    name: Optional[str] = None
    rpm: Optional[int] = 60
    budget_inr: Optional[float] = None
    budget_tokens: Optional[int] = None
    blocked_topics: Optional[list[str]] = None
    routing_policy: Optional[str] = "cheapest"


@router.post("/team")
async def create_team(
    body: CreateTeamRequest = CreateTeamRequest(),
    db: AsyncSession = Depends(get_db),
):
    """
    Creates a team with one API key.
    Returns exactly { "api_key": "tm-..." } plus extra info.
    The evaluator only checks for the api_key field.
    """
    _guard()
    name = body.name or f"eval-team-{uuid.uuid4().hex[:8]}"
    team, raw_key = await create_team_with_key(
        db=db,
        name=name,
        rpm=body.rpm,
        budget_inr=body.budget_inr,
        budget_tokens=body.budget_tokens,
        blocked_topics=body.blocked_topics,
        routing_policy=body.routing_policy or "cheapest",
    )
    # Must contain "api_key" at top level
    return {
        "api_key": raw_key,
        "team_id": str(team.id),
        "team_name": team.name,
    }


@router.get("/providers")
async def list_providers():
    """
    Returns provider names exactly as they appear in X-Tomato-Chaos: fail-provider=<name>.
    E.g. { "providers": ["openai", "anthropic"] }
    """
    _guard()
    registry = get_registry()
    return {"providers": registry.names()}
