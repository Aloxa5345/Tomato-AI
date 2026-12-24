"""
Semantic cache using pgvector cosine similarity.

Safety rules that prevent wrong answers:
  1. Team isolation  — cache lookups are scoped to team_id; team A never sees team B's cache.
  2. Model match     — only return a cached response if the model matches.
  3. Similarity gate — similarity must exceed configurable threshold (default 0.92).
  4. TTL             — entries expire; stale knowledge is never served.
  5. No tool-call caching — requests with tools are never cached (non-deterministic).
"""
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.db_models import CacheEmbedding


async def _embed(messages: list[dict]) -> Optional[list[float]]:
    """Get embedding for the conversation."""
    # Build a canonical string from the messages
    canonical = json.dumps(messages, sort_keys=True, ensure_ascii=False)
    try:
        if settings.embedding_provider == "openai":
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=settings.openai_api_key)
            resp = await client.embeddings.create(
                model=settings.embedding_model,
                input=canonical,
            )
            return resp.data[0].embedding
    except Exception:
        return None
    return None


def _request_hash(messages: list[dict], model: str) -> str:
    canonical = json.dumps({"messages": messages, "model": model}, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


async def lookup(
    db: AsyncSession,
    team_id: str,
    messages: list[dict],
    model: str,
) -> Optional[str]:
    """Return cached response text, or None on miss."""
    embedding = await _embed(messages)
    if embedding is None:
        return None

    req_hash = _request_hash(messages, model)
    now = datetime.now(timezone.utc)

    # Find most similar unexpired entry for this team+model
    result = await db.execute(
        text("""
            SELECT id, response, 1 - (embedding <=> :emb::vector) AS similarity
            FROM cache_embeddings
            WHERE team_id = :team_id
              AND model = :model
              AND expires_at > :now
            ORDER BY embedding <=> :emb::vector
            LIMIT 1
        """),
        {"emb": str(embedding), "team_id": str(team_id), "model": model, "now": now},
    )
    row = result.fetchone()
    if row is None:
        return None

    cache_id, response, similarity = row
    if similarity < settings.cache_similarity_threshold:
        return None

    # Increment hit count
    await db.execute(
        text("UPDATE cache_embeddings SET hit_count = hit_count + 1 WHERE id = :id"),
        {"id": cache_id},
    )
    await db.commit()
    return response


async def store(
    db: AsyncSession,
    team_id: str,
    messages: list[dict],
    model: str,
    response: str,
    ttl_seconds: Optional[int] = None,
):
    """Store a response in the cache."""
    embedding = await _embed(messages)
    if embedding is None:
        return

    ttl = ttl_seconds or settings.cache_ttl_seconds
    req_hash = _request_hash(messages, model)
    now = datetime.now(timezone.utc)

    cache_key = f"{team_id}:{req_hash[:16]}"
    entry = CacheEmbedding(
        team_id=team_id,
        cache_key=cache_key,
        embedding=embedding,
        request_hash=req_hash,
        response=response,
        model=model,
        expires_at=now + timedelta(seconds=ttl),
    )
    db.add(entry)
    await db.commit()


async def get_hit_rate(db: AsyncSession, team_id: str) -> dict:
    """Return hit_count / total_entries for this team."""
    result = await db.execute(
        text("""
            SELECT COUNT(*) AS total, COALESCE(SUM(hit_count), 0) AS hits
            FROM cache_embeddings
            WHERE team_id = :team_id
        """),
        {"team_id": str(team_id)},
    )
    row = result.fetchone()
    total, hits = row.total, row.hits
    rate = round(hits / total, 4) if total > 0 else 0.0
    return {"total_entries": total, "total_hits": hits, "hit_rate": rate}
