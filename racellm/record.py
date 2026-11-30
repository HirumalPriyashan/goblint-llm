"""The result record (one JSONL line per task) and the per-task log.

Records keep the fields scripts/score.py reads (yml, subdir, expected, verdict,
bugfinder_verdict, wall_s), so Goblint and LLM result files score side by side.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from racellm.answer import Answer
from racellm.answer.verdicts import to_svcomp
from racellm.experiment import RunConfig
from racellm.llm.models import ModelInfo
from racellm.tasks import Task


def log_path(logdir: Path, task: Task) -> Path:
    return Path(logdir) / f"{task.slug}.json"


def write_log(path: Path, task: Task, program: str, calls: list, error: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"yml": task.yml, "expected": task.expected, "program": program,
                   "calls": calls, "error": error}, f, indent=1, ensure_ascii=False)


def build(task: Task, cfg: RunConfig, status: str, answer: Optional[Answer], ctx, wall_s: float,
          log: Path, out: Path, model: ModelInfo, prompt_sha: str, notes: dict = None, error: str = "") -> dict:
    usage = ctx.usage
    verdict = to_svcomp(answer.verdict) if answer and status == "done" else "error"
    completions = [c["completion"] for c in ctx.calls]
    return {
        # --- fields shared with run_goblint.py / read by score.py
        "yml": task.yml, "subdir": task.subdir, "expected": task.expected,
        "verdict": verdict, "bugfinder_verdict": verdict, "status": status,
        "wall_s": wall_s, "loc": task.loc,
        "log": os.path.relpath(log, os.path.dirname(os.path.abspath(out))),
        # --- what produced it
        "tool": "llm", "model": cfg.model, "served_model": completions[-1]["model"] if completions else "",
        "method": cfg.method, "method_options": cfg.method_options, "prompt": cfg.prompt, "prompt_sha": prompt_sha,
        "reasoning_effort": cfg.reasoning_effort, "temperature": cfg.temperature, "tag": cfg.tag,
        # --- the answer
        "answer": answer.to_dict() if answer else None,
        "explanation": answer.explanation if answer else "",
        # --- cost
        "calls": usage.calls, "prompt_tokens": usage.prompt_tokens, "completion_tokens": usage.completion_tokens,
        "cost_usd": round(model.cost_usd(usage), 6) if model.input_price or model.output_price else None,
        "truncated": any(c["finish_reason"] == "length" for c in completions),
        "program_chars": len(ctx.program),
        "facts_error": ctx.facts_error,
        "notes": notes or {}, "error": error[:500],
    }
