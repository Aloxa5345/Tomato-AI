"""
Refund agent HTTP server — provides a simple API over the agent loop.
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from app.agent import run_agent
from app.mock_orders import ORDERS

app = FastAPI(title="Tomato Refund Agent", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RefundRequest(BaseModel):
    message: str
    model: Optional[str] = "auto"


@app.get("/health")
async def health():
    return {"status": "ok", "service": "refund-agent"}


@app.get("/orders")
async def list_orders():
    """Return mock orders for demo purposes."""
    return {"orders": list(ORDERS.values())}


@app.post("/resolve")
async def resolve(body: RefundRequest):
    """Run the refund agent for a user query."""
    try:
        result = await run_agent(body.message, model=body.model)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
