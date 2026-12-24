"""
Prompt registry API — versioned prompts with variables.

POST /api/prompts           — create a new prompt version
GET  /api/prompts           — list all prompts
GET  /api/prompts/{name}    — get active version of a prompt
POST /api/prompts/{name}/promote — promote a version to active (no deploy needed)
"""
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


@router.post("")
async def create_prompt(body: CreatePromptRequest, db: AsyncSession = Depends(get_db)):
    # Find latest version for this name
    result = await db.execute(
        select(Prompt).where(Prompt.name == body.name).order_by(Prompt.version.desc()).limit(1)
    )
    latest = result.scalar_one_or_none()
    next_version = (latest.version + 1) if latest else 1

    prompt = Prompt(
        name=body.name,
        version=next_version,
        content=body.content,
        variables=body.variables or [],
        team_id=uuid.UUID(body.team_id) if body.team_id else None,
        is_active=False,
    )
    db.add(prompt)
    await db.commit()
    await db.refresh(prompt)
    return {"id": str(prompt.id), "name": prompt.name, "version": prompt.version}


@router.get("")
async def list_prompts(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Prompt).order_by(Prompt.name, Prompt.version))
    prompts = result.scalars().all()
    return {"prompts": [
        {"id": str(p.id), "name": p.name, "version": p.version,
         "is_active": p.is_active, "variables": p.variables}
        for p in prompts
    ]}


@router.get("/{name}")
async def get_active_prompt(name: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Prompt).where(Prompt.name == name, Prompt.is_active == True).limit(1)
    )
    prompt = result.scalar_one_or_none()
    if not prompt:
        # Fall back to latest version
        result = await db.execute(
            select(Prompt).where(Prompt.name == name).order_by(Prompt.version.desc()).limit(1)
        )
        prompt = result.scalar_one_or_none()
    if not prompt:
        raise HTTPException(status_code=404, detail=f"Prompt '{name}' not found")
    return {
        "id": str(prompt.id), "name": prompt.name, "version": prompt.version,
        "content": prompt.content, "variables": prompt.variables, "is_active": prompt.is_active,
    }


@router.post("/{name}/promote")
async def promote_prompt(name: str, body: PromoteRequest, db: AsyncSession = Depends(get_db)):
    """Promote a specific version without redeploying the application."""
    # Deactivate all versions of this prompt
    result = await db.execute(select(Prompt).where(Prompt.name == name))
    all_versions = result.scalars().all()
    for p in all_versions:
        p.is_active = False

    # Activate the requested version
    target = next((p for p in all_versions if p.version == body.version), None)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Version {body.version} of '{name}' not found")

    target.is_active = True
    await db.commit()
    return {"message": f"Promoted {name} v{body.version}", "prompt_id": str(target.id)}
