"""
API key authentication.
Keys are stored as SHA-256 hashes; the raw key is only returned at creation time.
"""
import hashlib
import secrets
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.db_models import ApiKey, Team


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_key() -> str:
    return "tm-" + secrets.token_urlsafe(32)


async def authenticate(db: AsyncSession, raw_key: str) -> Optional[tuple[ApiKey, Team]]:
    """Return (ApiKey, Team) if key is valid and active, else None."""
    h = _hash_key(raw_key)
    result = await db.execute(
        select(ApiKey)
        .options(selectinload(ApiKey.team))
        .where(ApiKey.key_hash == h, ApiKey.is_active == True)
    )
    api_key = result.scalar_one_or_none()
    if api_key is None:
        return None
    return api_key, api_key.team


async def create_team_with_key(
    db: AsyncSession,
    name: str,
    rpm: Optional[int] = 60,
    budget_inr: Optional[float] = None,
    budget_tokens: Optional[int] = None,
    blocked_topics: Optional[list[str]] = None,
    routing_policy: str = "cheapest",
) -> tuple[Team, str]:
    """Create a team + one API key. Returns (Team, raw_key)."""
    from app.models.db_models import Team, ApiKey
    import uuid

    team = Team(
        name=name,
        routing_policy=routing_policy,
        budget_inr=budget_inr,
        budget_tokens=budget_tokens,
        blocked_topics=blocked_topics or [],
    )
    db.add(team)
    await db.flush()

    raw_key = generate_key()
    api_key = ApiKey(
        team_id=team.id,
        key_hash=_hash_key(raw_key),
        rpm_limit=rpm or 60,
    )
    db.add(api_key)
    await db.commit()
    await db.refresh(team)
    return team, raw_key
