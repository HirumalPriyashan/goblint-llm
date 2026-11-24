"""Endpoint settings (from the environment) and per-call sampling parameters."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional

from racellm.config import env, env_number
from racellm.llm.errors import LLMError


@dataclass(frozen=True)
class Endpoint:
    base_url: str
    api_key: str
    timeout: int = 300
    retries: int = 4

    @property
    def missing(self) -> list:
        return [n for n, v in (("SOCLAAS_BASE_URL", self.base_url), ("SOCLAAS_API_KEY", self.api_key)) if not v]

    def check(self) -> None:
        if self.missing:
            raise LLMError(f"LLM endpoint not configured: set {', '.join(self.missing)} in .env")

    def url(self, path: str) -> str:
        """`path` is relative to the API root, e.g. "/models" or "/chat/completions"."""
        base = self.base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            base = base[: -len("/chat/completions")]
        return base + path


def endpoint() -> Endpoint:
    return Endpoint(base_url=env("SOCLAAS_BASE_URL"), api_key=env("SOCLAAS_API_KEY"),
                    timeout=env_number("SOCLAAS_TIMEOUT", 300, int),
                    retries=env_number("SOCLAAS_RETRIES", 4, int))


def default_model() -> str:
    return env("SOCLAAS_MODEL") or "default"


@dataclass(frozen=True)
class Sampling:
    """What is sent with each chat request besides the messages."""
    model: str
    temperature: float = 0.0
    max_tokens: int = 8192
    reasoning_effort: Optional[str] = None   # only for models that list it in supported_parameters
    json_mode: bool = False                  # response_format={"type": "json_object"}
    seed: Optional[int] = None

    def with_(self, **changes) -> "Sampling":
        return replace(self, **changes)

    def payload(self) -> dict:
        p = {"model": self.model, "temperature": self.temperature, "max_tokens": self.max_tokens}
        if self.reasoning_effort:
            p["reasoning_effort"] = self.reasoning_effort
        if self.json_mode:
            p["response_format"] = {"type": "json_object"}
        if self.seed is not None:
            p["seed"] = self.seed
        return p
