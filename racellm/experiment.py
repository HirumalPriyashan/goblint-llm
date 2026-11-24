"""One run's configuration: which model, method, prompt and cleaners; and where its output goes."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from racellm.config import BENCH_DIR, RESULTS_DIR
from racellm.llm.settings import Sampling
from racellm.source import DEFAULT_CLEANERS


@dataclass(frozen=True)
class RunConfig:
    model: str
    method: str = "direct"
    method_options: dict = field(default_factory=dict)
    prompt: str = "zero_shot"
    cleaners: tuple = DEFAULT_CLEANERS
    numbered: bool = True
    temperature: float = 0.0
    max_tokens: int = 8192
    reasoning_effort: Optional[str] = None
    json_mode: bool = False
    seed: Optional[int] = None
    tag: str = ""                       # free-form label to tell apart runs that differ otherwise
    bench: Path = BENCH_DIR

    def sampling(self) -> Sampling:
        return Sampling(model=self.model, temperature=self.temperature, max_tokens=self.max_tokens,
                        reasoning_effort=self.reasoning_effort, json_mode=self.json_mode, seed=self.seed)

    @property
    def run_name(self) -> str:
        """e.g. direct-zero_shot__qwen3.6-35b, or vote-step_by_step-v2__x-test-1-rhigh"""
        what = "-".join(p for p in (self.method, self.prompt, self.tag) if p)
        model = re.sub(r"[^\w.-]+", "-", self.model)
        effort = f"-r{self.reasoning_effort}" if self.reasoning_effort else ""
        return f"{what}__{model}{effort}"

    def output_path(self, tasks_path) -> Path:
        return RESULTS_DIR / Path(tasks_path).stem / f"{self.run_name}.jsonl"

    def describe(self) -> dict:
        d = asdict(self)
        d["bench"] = str(self.bench)
        d["cleaners"] = list(self.cleaners)
        return d
