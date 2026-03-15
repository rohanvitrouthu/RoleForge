from dataclasses import dataclass


@dataclass
class LLMCallMeta:
    backend: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_estimate_usd: float
