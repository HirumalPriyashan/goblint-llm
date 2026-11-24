"""Chat completions: messages in, a Completion (text, reasoning, usage, latency) out."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Optional

from racellm.llm import http
from racellm.llm.errors import LLMError
from racellm.llm.settings import Endpoint, Sampling, endpoint


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.prompt_tokens + other.prompt_tokens,
                     self.completion_tokens + other.completion_tokens, self.calls + other.calls)

    @classmethod
    def from_api(cls, data: Optional[dict]) -> "Usage":
        data = data or {}
        return cls(int(data.get("prompt_tokens") or 0), int(data.get("completion_tokens") or 0), 1)


@dataclass
class Completion:
    text: str
    reasoning: str = ""            # reasoning_content / reasoning, for models that expose it
    finish_reason: str = ""        # "length" means max_tokens cut the reply off
    model: str = ""                # the model the server says answered (aliases resolve here)
    usage: Usage = field(default_factory=Usage)
    latency_s: float = 0.0

    def to_log(self) -> dict:
        return asdict(self)


class ChatClient:
    """Thread-safe: holds only immutable settings, so one instance serves all worker threads."""

    def __init__(self, ep: Optional[Endpoint] = None):
        self.endpoint = ep or endpoint()

    def chat(self, messages: list, sampling: Sampling) -> Completion:
        payload = {**sampling.payload(), "messages": messages}
        t0 = time.time()
        data = http.request_json(self.endpoint, "POST", "/chat/completions", payload)
        latency = round(time.time() - t0, 2)
        try:
            choice = data["choices"][0]
            message = choice.get("message") or {}
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"unexpected chat reply: {json.dumps(data)[:300]}") from None
        return Completion(text=message.get("content") or "",
                          reasoning=message.get("reasoning_content") or message.get("reasoning") or "",
                          finish_reason=choice.get("finish_reason") or "",
                          model=data.get("model") or sampling.model,
                          usage=Usage.from_api(data.get("usage")), latency_s=latency)
