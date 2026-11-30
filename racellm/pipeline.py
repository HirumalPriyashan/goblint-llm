"""Analysing one task end to end: source -> program text -> method -> record + log."""

from __future__ import annotations

import time
from pathlib import Path

from racellm import facts, methods, record, source
from racellm.answer import AnswerParseError
from racellm.experiment import RunConfig
from racellm.llm.client import ChatClient
from racellm.llm.errors import LLMError
from racellm.llm.models import ModelInfo
from racellm.methods.base import Method
from racellm.methods.context import Context
from racellm.prompts import Prompt
from racellm.tasks import Task, read_source, source_file


def build_context(task: Task, cfg: RunConfig, prompt: Prompt, client: ChatClient) -> Context:
    original = read_source(task, cfg.bench)
    shown = source.apply(original, cfg.cleaners)
    program = source.number_lines(shown) if cfg.numbered else shown
    ctx = Context(task=task, program=program, prompt=prompt, client=client, sampling=cfg.sampling(), shown=shown)
    if prompt.uses("facts") or methods.get(cfg.method).needs_facts:
        try:
            ctx.view = facts.analyse(source_file(task, cfg.bench), original, shown, task.arch)
            ctx.variables["facts"] = facts.render(ctx.view)
        except facts.FactsError as exc:       # the model still gets the program; the record says why
            ctx.variables["facts"], ctx.facts_error = facts.UNAVAILABLE, str(exc)
    return ctx


def analyze(task: Task, cfg: RunConfig, method: Method, prompt: Prompt, client: ChatClient,
            model: ModelInfo, out: Path, logdir: Path) -> dict:
    t0 = time.time()
    answer, notes, error, status = None, {}, "", "done"
    try:
        ctx = build_context(task, cfg, prompt, client)
    except OSError as exc:        # task file missing or unreadable (e.g. wrong --bench)
        ctx = Context(task=task, program="", prompt=prompt, client=client, sampling=cfg.sampling())
        status, error = "input_error", f"can't read {task.input}: {exc}"
    try:
        if status == "done":
            result = method.analyze(ctx)
            answer, notes = result.answer, result.notes
    except AnswerParseError as exc:     # no reply in the requested format: the reason is the error
        status, error, notes = "parse_error", exc.reason, exc.notes
    except LLMError as exc:
        status, error = "api_error", str(exc)
    wall = round(time.time() - t0, 2)
    log = record.log_path(logdir, task)
    record.write_log(log, task, ctx.program, ctx.calls, error)
    return record.build(task, cfg, status, answer, ctx, wall, log, out, model, prompt.sha, notes, error)
