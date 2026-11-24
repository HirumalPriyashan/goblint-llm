"""The same experiment for many models, one result file each."""

from __future__ import annotations

from dataclasses import replace
from typing import Callable

from racellm.experiment import RunConfig
from racellm.llm.client import ChatClient
from racellm.runner import RunAborted, run


def _say(line: str) -> None:
    print(line, flush=True)


def sweep(base: RunConfig, tasks: list, tasks_path, models: list, jobs: int = 4, limit=None,
          client: ChatClient = None, progress: Callable[[str], None] = None) -> list:
    """`models` is a list of ModelInfo. A requested reasoning effort is sent only to models that
    support it. A model whose endpoint keeps failing is skipped. Returns the result files."""
    progress = progress or _say
    client = client or ChatClient()
    outputs = []
    for k, model in enumerate(models, 1):
        effort = base.reasoning_effort if model.supports_effort(base.reasoning_effort) else None
        cfg = replace(base, model=model.id, reasoning_effort=effort)
        out = cfg.output_path(tasks_path)
        progress(f"\n=== model {k}/{len(models)}: {model.id} ({model.display_name})"
                 + (f", reasoning_effort={effort}" if effort else ""))
        try:
            run(cfg, tasks, out, tasks_path=tasks_path, jobs=jobs, limit=limit, client=client,
                model=model, progress=progress)
        except RunAborted as exc:
            progress(f"!!! skipped: {exc}")
        if out.exists():
            outputs.append(out)
    return outputs
