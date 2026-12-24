"""
Token cost accounting in INR.
Approximate per-model rates; falls back to settings defaults.
"""
from app.config import settings

# INR per 1k tokens (input, output)
_COSTS = {
    "gpt-4o-mini":              (0.012, 0.050),   # cheap
    "gpt-4o":                   (0.415, 1.245),
    "gpt-3.5-turbo":            (0.041, 0.124),
    "gpt-4-turbo":              (0.830, 2.490),
    "claude-3-haiku-20240307":  (0.021, 0.104),
    "claude-3-5-sonnet-20241022": (0.249, 1.245),
    "claude-3-opus-20240229":   (1.245, 6.225),
}


def compute_cost_inr(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    input_rate, output_rate = _COSTS.get(
        model,
        (settings.inr_per_1k_input_tokens, settings.inr_per_1k_output_tokens)
    )
    return (prompt_tokens / 1000) * input_rate + (completion_tokens / 1000) * output_rate
