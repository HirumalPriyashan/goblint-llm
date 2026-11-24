"""The model catalogue from GET /models: which models can chat, aliases, context, pricing."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from typing import Optional

from racellm.llm import http
from racellm.llm.client import Usage
from racellm.llm.settings import Endpoint, endpoint


@dataclass(frozen=True)
class ModelInfo:
    id: str
    display_name: str = ""
    context_length: int = 0
    capabilities: tuple = ()
    input_price: float = 0.0      # microdollars per million tokens, as the API reports it
    output_price: float = 0.0
    reasoning_efforts: tuple = ()  # empty: the model takes no reasoning_effort
    alias_of: str = ""

    @property
    def is_chat(self) -> bool:
        return "chat" in self.capabilities

    def supports_effort(self, effort: Optional[str]) -> bool:
        return bool(effort) and effort in self.reasoning_efforts

    def cost_usd(self, usage: Usage) -> float:
        micro = usage.prompt_tokens * self.input_price + usage.completion_tokens * self.output_price
        return micro / 1e6 / 1e6

    @classmethod
    def from_api(cls, m: dict) -> "ModelInfo":
        meta = m.get("soclaas") or {}
        return cls(id=m["id"], display_name=meta.get("display_name") or m["id"],
                   context_length=int(m.get("context_length") or m.get("max_model_len") or 0),
                   capabilities=tuple(meta.get("capabilities") or ()),
                   input_price=float(meta.get("input_microdollars_per_million_tokens") or 0),
                   output_price=float(meta.get("output_microdollars_per_million_tokens") or 0),
                   reasoning_efforts=tuple((m.get("reasoning") or {}).get("supported_efforts") or ()),
                   alias_of=meta.get("alias_of") or "")


def list_models(ep: Optional[Endpoint] = None) -> list:
    data = http.request_json(ep or endpoint(), "GET", "/models")
    return [ModelInfo.from_api(m) for m in data.get("data") or []]


def chat_models(models: list, include_aliases: bool = False) -> list:
    return [m for m in models if m.is_chat and (include_aliases or not m.alias_of)]


def select(models: list, spec: str = "all", exclude: str = "") -> list:
    """Pick chat models by a comma list of ids or glob patterns ("all", "qwen*", "llama3.1:8b,x-test-*").
    Aliases are skipped unless named explicitly, so "all" runs each underlying model once."""
    patterns = [p.strip() for p in spec.split(",") if p.strip()] or ["all"]
    drop = [p.strip() for p in exclude.split(",") if p.strip()]
    chosen = []
    for m in chat_models(models, include_aliases=True):
        named = m.id in patterns
        matched = named or any(p == "all" or fnmatch.fnmatch(m.id, p) for p in patterns)
        if not matched or (m.alias_of and not named):
            continue
        if any(fnmatch.fnmatch(m.id, p) for p in drop):
            continue
        chosen.append(m)
    return chosen


def lookup(models: list, model_id: str) -> ModelInfo:
    for m in models:
        if m.id == model_id:
            return m
    return ModelInfo(id=model_id)   # unknown to the catalogue: no pricing, no reasoning options
