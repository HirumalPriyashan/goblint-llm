"""Running one experiment over many tasks: parallel, resumable, one JSONL line per task.

Rerunning the same command resumes. Tasks that ended in an API or input error are dropped from
the file and tried again; answered tasks (including parse errors) are kept.
"""

from __future__ import annotations

import json
import threading
from dataclasses import asdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from racellm import methods, pipeline, prompts
from racellm.experiment import RunConfig
from racellm.llm.client import ChatClient
from racellm.llm.models import ModelInfo

MAX_CONSECUTIVE_API_ERRORS = 5
RETRY_STATUSES = ("api_error", "input_error")   # not answers: dropped and rerun on resume


class RunAborted(RuntimeError):
    """The endpoint kept failing (model down, quota, network): stop instead of burning retries."""


def _say(line: str) -> None:
    print(line, flush=True)


def _load_kept(out: Path) -> list:
    if not out.exists():
        return []
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
    kept = [r for r in rows if r.get("status") not in RETRY_STATUSES]
    if len(kept) != len(rows):
        out.write_text("".join(json.dumps(r) + "\n" for r in kept), encoding="utf-8")
    return kept


def _write_manifest(out: Path, cfg: RunConfig, model: ModelInfo, tasks_path, prompt_sha: str) -> None:
    manifest = {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "tasks": str(tasks_path), "config": cfg.describe(), "prompt_sha": prompt_sha,
                "model_info": asdict(model)}
    out.with_suffix(".run.json").write_text(json.dumps(manifest, indent=1, default=list), encoding="utf-8")


def _line(i: int, n: int, r: dict) -> str:
    said = (r.get("answer") or {}).get("verdict") or r["status"]
    mark = "ok " if r["verdict"] == r["expected"] else ("-- " if r["verdict"] in ("unknown", "error") else "XX ")
    return (f"[{i}/{n}] {mark}{said:8} -> {r['verdict']:7} (expected {r['expected']:5}) {r['wall_s']:6.1f}s "
            f"{r['prompt_tokens']:>6}+{r['completion_tokens']:<6} {r['yml'].rsplit('/', 1)[-1]}")


def run(cfg: RunConfig, tasks: list, out: Path, tasks_path="", jobs: int = 4, limit: Optional[int] = None,
        client: Optional[ChatClient] = None, model: Optional[ModelInfo] = None,
        progress: Callable[[str], None] = None) -> Path:
    progress = progress or _say
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    logdir = out.parent / f"logs_{out.stem}"
    client = client or ChatClient()
    model = model or ModelInfo(id=cfg.model)
    method = methods.create(cfg.method, cfg.method_options)
    prompt = prompts.load(cfg.prompt)

    done = {r["yml"] for r in _load_kept(out)}
    todo = [t for t in tasks if t.yml not in done]
    if limit is not None:
        todo = todo[:limit]
    progress(f"{cfg.run_name}: {len(tasks)} tasks, {len(done)} done, {len(todo)} to run, jobs={jobs} -> {out}")
    if not todo:
        return out
    _write_manifest(out, cfg, model, tasks_path, prompt.sha)

    lock, streak, answered = threading.Lock(), [0], [0]
    stop = threading.Event()

    def one(task):
        if stop.is_set():
            return None
        return pipeline.analyze(task, cfg, method, prompt, client, model, out, logdir)

    with open(out, "a", encoding="utf-8") as f, ThreadPoolExecutor(max(1, jobs)) as pool:
        futures = [pool.submit(one, t) for t in todo]
        for i, fut in enumerate(as_completed(futures), 1):
            r = None if fut.cancelled() else fut.result()
            if r is None:
                continue
            with lock:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
                if r["status"] == "api_error":
                    streak[0] += 1
                else:
                    streak[0], answered[0] = 0, answered[0] + 1
            progress(_line(i, len(todo), r) + (f"  [{r['error'][:120]}]" if r["error"] else ""))
            if streak[0] >= MAX_CONSECUTIVE_API_ERRORS and not stop.is_set():
                stop.set()
                for other in futures:
                    other.cancel()
    if stop.is_set():
        raise RunAborted(f"{cfg.model}: {MAX_CONSECUTIVE_API_ERRORS} API errors in a row "
                         f"({answered[0]} tasks answered); rerun to resume")
    return out
