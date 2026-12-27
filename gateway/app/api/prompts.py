"""
Prompt registry API — versioned prompts with variables.

POST /api/prompts                  — create a new prompt version
GET  /api/prompts                  — list all prompts (grouped with versions)
GET  /api/prompts/{name}           — get active version of a prompt
POST /api/prompts/{name}/promote   — promote a version to active (no deploy needed)
POST /api/prompts/{name}/render    — render a prompt with variable substitution
"""
import re
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.db_models import Prompt

router = APIRouter(prefix="/api/prompts", tags=["prompts"])


class CreatePromptRequest(BaseModel):
    name: str
    content: str
    variables: Optional[list[str]] = []
    team_id: Optional[str] = None


class PromoteRequest(BaseModel):
    version: int


class RenderRequest(BaseModel):
    version: Optional[int] = None          # None → use active version
    variables: dict = {}                   # {"customer_name": "Rahul", ...}


def _render(content: str, variables: dict) -> tuple[str, list[str]]:
    """
    Replace {{var}} placeholders with values.
    Returns (rendered_content, list_of_missing_vars).
    """
    missing = []
    def replace(m):
        key = m.group(1).strip()
        if key in variables:
            return str(variables[key])
        missing.append(key)
        return m.group(0)          # leave unreplaced
    rendered = re.sub(r'\{\{([^}]+)\}\}', replace, content)
    return rendered, missing


@router.post("")
async def create_prompt(body: CreatePromptRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Prompt).where(Prompt.name == body.name).order_by(Prompt.version.desc()).limit(1)
    )
    latest = result.scalar_one_or_none()
    next_version = (latest.version + 1) if latest else 1

    # Auto-detect variables from {{...}} if caller didn't supply them
    detected = re.findall(r'\{\{([^}]+)\}\}', body.content)
    declared = body.variables or []
    merged   = list(dict.fromkeys(declared + [v.strip() for v in detected]))

    prompt = Prompt(
        name=body.name,
        version=next_version,
        content=body.content,
        variables=merged,
        team_id=uuid.UUID(body.team_id) if body.team_id else None,
        is_active=False,
    )
    db.add(prompt)
    await db.commit()
    await db.refresh(prompt)
    return {
        "id": str(prompt.id),
        "name": prompt.name,
        "version": prompt.version,
        "variables": prompt.variables,
    }


@router.get("")
async def list_prompts(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Prompt).order_by(Prompt.name, Prompt.version))
    prompts = result.scalars().all()
    return {"prompts": [
        {
            "id":         str(p.id),
            "name":       p.name,
            "version":    p.version,
            "is_active":  p.is_active,
            "variables":  p.variables,
            "content":    p.content,
            "created_at": str(p.created_at),
        }
        for p in prompts
    ]}


@router.get("/{name}")
async def get_active_prompt(name: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Prompt).where(Prompt.name == name, Prompt.is_active == True).limit(1)
    )
    prompt = result.scalar_one_or_none()
    if not prompt:
        result = await db.execute(
            select(Prompt).where(Prompt.name == name).order_by(Prompt.version.desc()).limit(1)
        )
        prompt = result.scalar_one_or_none()
    if not prompt:
        raise HTTPException(status_code=404, detail=f"Prompt '{name}' not found")
    return {
        "id":        str(prompt.id),
        "name":      prompt.name,
        "version":   prompt.version,
        "content":   prompt.content,
        "variables": prompt.variables,
        "is_active": prompt.is_active,
    }


@router.post("/{name}/promote")
async def promote_prompt(name: str, body: PromoteRequest, db: AsyncSession = Depends(get_db)):
    """Promote a specific version without redeploying the application."""
    result = await db.execute(select(Prompt).where(Prompt.name == name))
    all_versions = result.scalars().all()
    if not all_versions:
        raise HTTPException(status_code=404, detail=f"Prompt '{name}' not found")

    for p in all_versions:
        p.is_active = False

    target = next((p for p in all_versions if p.version == body.version), None)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Version {body.version} of '{name}' not found")

    target.is_active = True
    await db.commit()
    return {
        "message":   f"Promoted {name} v{body.version} — live immediately, no redeploy needed",
        "prompt_id": str(target.id),
        "name":      name,
        "version":   body.version,
    }


@router.post("/{name}/render")
async def render_prompt(name: str, body: RenderRequest, db: AsyncSession = Depends(get_db)):
    """
    Substitute {{variable}} placeholders in a prompt and return the rendered text.
    Use version=N to render a specific version; omit to use the active version.
    """
    if body.version is not None:
        result = await db.execute(
            select(Prompt).where(Prompt.name == name, Prompt.version == body.version)
        )
    else:
        result = await db.execute(
            select(Prompt).where(Prompt.name == name, Prompt.is_active == True).limit(1)
        )
        if result is None:
            result = await db.execute(
                select(Prompt).where(Prompt.name == name).order_by(Prompt.version.desc()).limit(1)
            )

    prompt = result.scalar_one_or_none()
    if not prompt:
        raise HTTPException(status_code=404, detail=f"Prompt '{name}' not found")

    rendered, missing = _render(prompt.content, body.variables)
    return {
        "name":      prompt.name,
        "version":   prompt.version,
        "rendered":  rendered,
        "missing":   missing,
        "variables": prompt.variables,
    }
