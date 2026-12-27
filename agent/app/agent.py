"""
Refund-resolution agent.

Uses the OpenAI tools API (function calling) through the Tomato gateway.
ALL LLM calls go through gateway — never directly to any provider.
"""
import json
import os
from typing import Optional

import httpx
from app.mock_orders import get_order, check_refund_eligibility, process_refund

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://localhost:8000")
AGENT_API_KEY = os.environ.get("AGENT_API_KEY", "")

SYSTEM_PROMPT = """You are a helpful refund-resolution agent for Tomato, an e-commerce platform.
You help customers resolve refund issues professionally and efficiently.

You have access to these tools:
- get_order: Look up order details by order ID
- check_refund_eligibility: Check if an order is eligible for refund
- process_refund: Process an approved refund

Always:
1. Verify the order exists before proceeding
2. Check eligibility before processing a refund
3. Be empathetic and professional
4. Confirm the refund amount before processing
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Get order details by order ID",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order ID (e.g. ORD-001)"}
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_refund_eligibility",
            "description": "Check if an order is eligible for a refund",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"}
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "process_refund",
            "description": "Process a refund for an eligible order",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string", "description": "Reason for the refund"},
                },
                "required": ["order_id", "reason"],
            },
        },
    },
]

TOOL_HANDLERS = {
    "get_order": lambda args: get_order(args["order_id"]) or {"error": "Order not found"},
    "check_refund_eligibility": lambda args: check_refund_eligibility(args["order_id"]),
    "process_refund": lambda args: process_refund(args["order_id"], args.get("reason", "")),
}


async def run_agent(user_message: str, model: str = "auto") -> dict:
    """
    Run the refund agent for one user message.
    Returns the final assistant response and the full conversation trace.
    """
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
    trace = []

    async with httpx.AsyncClient(timeout=60) as client:
        for _iteration in range(10):  # max tool call depth
            resp = await client.post(
                f"{GATEWAY_URL}/v1/chat/completions",
                json={
                    "model": model,
                    "messages": messages,
                    "tools": TOOLS,
                    "tool_choice": "auto",
                },
                headers={"Authorization": f"Bearer {AGENT_API_KEY}"},
            )
            resp.raise_for_status()
            data  = resp.json()
            hdrs  = resp.headers

            choice = data["choices"][0]
            message = choice["message"]
            finish_reason = choice.get("finish_reason", "stop")

            # Tomato metadata lives in response headers, not the body
            provider  = hdrs.get("x-tomato-provider", "")
            cost_inr  = float(hdrs.get("x-tomato-cost-inr", 0))
            cache_hit = hdrs.get("x-tomato-cache-hit", "false").lower() == "true"
            latency   = int(hdrs.get("x-tomato-latency-ms", 0))

            # Record trace entry
            trace.append({
                "iteration":    _iteration,
                "provider":     provider,
                "model":        data.get("model", model),
                "cost_inr":     cost_inr,
                "cache_hit":    cache_hit,
                "latency_ms":   latency,
                "finish_reason": finish_reason,
            })

            messages.append(message)

            if finish_reason == "tool_calls" or message.get("tool_calls"):
                # Execute tool calls
                for tc in message.get("tool_calls", []):
                    fn_name = tc["function"]["name"]
                    fn_args = json.loads(tc["function"]["arguments"])
                    handler = TOOL_HANDLERS.get(fn_name)
                    if handler:
                        result = handler(fn_args)
                    else:
                        result = {"error": f"Unknown tool: {fn_name}"}

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(result),
                    })
                    trace[-1]["tool_call"] = {"name": fn_name, "args": fn_args, "result": result}
            else:
                # Agent is done
                return {
                    "response":        message.get("content", ""),
                    "messages":        messages,
                    "trace":           trace,
                    "total_cost_inr":  sum(t.get("cost_inr", 0) for t in trace),
                    "total_latency_ms": sum(t.get("latency_ms", 0) for t in trace),
                }

    return {"response": "Max iterations reached", "messages": messages, "trace": trace, "total_cost_inr": 0}
