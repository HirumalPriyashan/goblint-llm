"""Command line: python3 -m racellm <command> ...   (run with -h for each command's options)

    models   list the endpoint's chat models (context, price, reasoning efforts)
    list     list methods, prompts and cleaners
    ask      analyse one C file or one benchmark task and print the verdict and explanation
    facts    print the facts the clang-based extractor finds in one C file or task (no API call)
    run      run one model over a task manifest -> results/llm/<manifest>/<run>.jsonl
    sweep    run the same experiment for many models
    report   score and compare result files (LLM and Goblint)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from racellm import facts, methods, prompts, report, source
from racellm.config import BENCH_DIR, RESULTS_DIR, manifests, resolve_tasks
from racellm.experiment import RunConfig
from racellm.llm import models as catalogue
from racellm.llm.client import ChatClient
from racellm.llm.errors import LLMError
from racellm.llm.settings import default_model
from racellm.runner import RunAborted, run
from racellm.sweep import sweep
from racellm.tasks import adhoc_task, load_manifest, read_source, source_file

# ------------------------------------------------------------------ shared options


def _add_experiment_args(p: argparse.ArgumentParser, model: bool = True) -> None:
    g = p.add_argument_group("experiment")
    if model:
        g.add_argument("--model", default=default_model(), help="model id (see `models`); default $SOCLAAS_MODEL")
    g.add_argument("--method", default="direct", help="analysis method (see `list`)")
    g.add_argument("-o", "--option", action="append", default=[], metavar="KEY=VALUE",
                   help="method option, e.g. -o samples=5 (repeatable)")
    g.add_argument("--prompt", default="zero_shot", help="prompt template (see `list`)")
    g.add_argument("--cleaners", default=",".join(source.DEFAULT_CLEANERS),
                   help="comma list of source cleaners, or 'none' (see `list`)")
    g.add_argument("--no-line-numbers", action="store_true", help="send the program without line numbers")
    g.add_argument("--temperature", type=float, default=0.0)
    g.add_argument("--max-tokens", type=int, default=8192, help="reply budget, reasoning included")
    g.add_argument("--reasoning-effort", default=None, help="e.g. low/medium/high; sent only to models that support it")
    g.add_argument("--json-mode", action="store_true", help="ask the server for response_format=json_object")
    g.add_argument("--seed", type=int, default=None)
    g.add_argument("--tag", default="", help="label added to the run name, to keep variants apart")
    g.add_argument("--bench", default=str(BENCH_DIR), help="sv-benchmarks root (default benchmarks/sv-benchmarks)")


def _options(pairs: list) -> dict:
    out = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--option needs KEY=VALUE, got {pair!r}")
        k, v = pair.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _config(a, model: str = None) -> RunConfig:
    cleaners = () if a.cleaners.strip() in ("", "none") else tuple(c.strip() for c in a.cleaners.split(","))
    cfg = RunConfig(model=model or a.model, method=a.method, method_options=_options(a.option), prompt=a.prompt,
                    cleaners=cleaners, numbered=not a.no_line_numbers, temperature=a.temperature,
                    max_tokens=a.max_tokens, reasoning_effort=a.reasoning_effort, json_mode=a.json_mode,
                    seed=a.seed, tag=a.tag, bench=Path(a.bench))
    methods.create(cfg.method, cfg.method_options)    # validate early
    prompts.load(cfg.prompt)
    source.apply("", cfg.cleaners)
    return cfg


def _model_info(model_id: str):
    """Catalogue entry for pricing and reasoning support; a stub if the catalogue can't be read."""
    try:
        listed = catalogue.list_models()
    except LLMError as exc:
        print(f"warning: can't read the model list ({exc}); cost and reasoning checks off", file=sys.stderr)
        return catalogue.ModelInfo(id=model_id)
    ids = {m.id for m in listed}
    if model_id not in ids:
        raise SystemExit(f"model {model_id!r} is not offered; chat models: "
                         + ", ".join(m.id for m in catalogue.chat_models(listed, include_aliases=True)))
    return catalogue.lookup(listed, model_id)


def _effort_for(cfg: RunConfig, info) -> RunConfig:
    from dataclasses import replace
    if cfg.reasoning_effort and info.reasoning_efforts and not info.supports_effort(cfg.reasoning_effort):
        print(f"note: {info.id} doesn't take reasoning_effort={cfg.reasoning_effort} "
              f"(supports: {', '.join(info.reasoning_efforts) or 'none'}); not sending it", file=sys.stderr)
        return replace(cfg, reasoning_effort=None)
    return cfg


def _find_task(ref: str):
    """A path to a C file, or a task's yml/input path as listed in a manifest."""
    p = Path(ref).expanduser()
    if p.is_file() and p.suffix in (".c", ".i", ".h"):
        return adhoc_task(p)
    for manifest in manifests():
        for t in load_manifest(manifest):
            if ref in (t.yml, t.input) or t.yml.endswith("/" + ref) or t.input.endswith("/" + ref):
                return t
    raise SystemExit(f"{ref!r} is neither a C file nor a task in " + ", ".join(map(str, manifests())))

# ------------------------------------------------------------------ commands


def cmd_models(a) -> int:
    listed = catalogue.list_models()
    shown = listed if a.all else catalogue.chat_models(listed, include_aliases=True)
    print(f"{'id':22} {'name':32} {'context':>8} {'$in/M':>7} {'$out/M':>7}  reasoning / alias")
    for m in shown:
        extra = f"alias of {m.alias_of}" if m.alias_of else ",".join(m.reasoning_efforts)
        if a.all and not m.is_chat:
            extra = "[" + ",".join(m.capabilities) + "]"
        print(f"{m.id:22} {m.display_name[:32]:32} {m.context_length:>8} {m.input_price / 1e6:>7.3f} "
              f"{m.output_price / 1e6:>7.3f}  {extra}")
    return 0


def cmd_list(a) -> int:
    print("methods:")
    for name, cls in methods.available().items():
        print(f"  {name:14} {cls.description}" + (f"  options: {cls.defaults}" if cls.defaults else ""))
    print("prompts:")
    for name in prompts.available():
        print(f"  {name}" + ("   (the verified method's judge)" if name.startswith("judge_") else ""))
    print("cleaners (default: " + ",".join(source.DEFAULT_CLEANERS) + "):")
    for name, doc in source.available().items():
        print(f"  {name:18} {doc}")
    return 0


def cmd_ask(a) -> int:
    from racellm import pipeline
    task = _find_task(a.target)
    cfg = _config(a)
    prompt = prompts.load(cfg.prompt)
    if a.dry_run:
        ctx = pipeline.build_context(task, cfg, prompt, client=None)
        for m in ctx.messages():
            print(f"===== {m['role']} =====\n{m['content']}\n")
        chars = sum(len(m["content"]) for m in ctx.messages())
        print(f"===== {chars} characters, roughly {chars // 4} tokens")
        return 0
    info = _model_info(cfg.model)
    cfg = _effort_for(cfg, info)
    out = Path(a.log_dir) / "ask.jsonl"
    r = pipeline.analyze(task, cfg, methods.create(cfg.method, cfg.method_options), prompt, ChatClient(),
                         info, out, Path(a.log_dir))
    if a.json:
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0
    ans = r["answer"] or {}
    print(f"task:      {task.yml}   (expected: {task.expected})")
    print(f"model:     {cfg.model} via {cfg.method}/{cfg.prompt}   {r['wall_s']}s, "
          f"{r['prompt_tokens']}+{r['completion_tokens']} tokens, {r['calls']} call(s)")
    print(f"verdict:   {ans.get('verdict', r['status'])}  (SV-COMP: {r['verdict']})  confidence={ans.get('confidence')}")
    for race in ans.get("races") or []:
        acc = "; ".join(f"line {x['line']} {x['kind']} in {x['function']}" for x in race["accesses"])
        print(f"race on:   {race['variable']}: {acc}")
    print(f"\n{ans.get('explanation') or r['error']}\n\nfull log: {Path(a.log_dir) / r['log']}")
    return 0


def cmd_facts(a) -> int:
    task = _find_task(a.target)
    cleaners = () if a.cleaners.strip() in ("", "none") else tuple(c.strip() for c in a.cleaners.split(","))
    bench = Path(a.bench)
    original = read_source(task, bench)
    shown = source.apply(original, cleaners)
    if a.program:
        print(source.number_lines(shown) + "\n")
    try:
        print(facts.describe(source_file(task, bench), original, shown, task.arch))
    except facts.FactsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def _tasks(a) -> list:
    try:
        a.tasks = str(resolve_tasks(a.tasks))
    except FileNotFoundError as exc:
        raise SystemExit(str(exc))
    return load_manifest(a.tasks)


def cmd_run(a) -> int:
    cfg = _config(a)
    info = _model_info(cfg.model)
    cfg = _effort_for(cfg, info)
    tasks = _tasks(a)
    out = Path(a.out) if a.out else cfg.output_path(a.tasks)
    try:
        run(cfg, tasks, out, tasks_path=a.tasks, jobs=a.jobs, limit=a.limit, model=info)
    except RunAborted as exc:
        print(f"aborted: {exc}", file=sys.stderr)
        return 2
    print("\n" + report.table([out]))
    return 0


def cmd_sweep(a) -> int:
    chosen = catalogue.select(catalogue.list_models(), a.models, a.exclude)
    if not chosen:
        raise SystemExit(f"no chat model matches {a.models!r}")
    print("models: " + ", ".join(m.id for m in chosen))
    cfg = _config(a, model=chosen[0].id)
    outs = sweep(cfg, _tasks(a), a.tasks, chosen, jobs=a.jobs, limit=a.limit)
    baseline = [Path(b) for b in a.baseline if Path(b).exists()]
    print("\n" + report.table(baseline + outs))
    return 0


def cmd_report(a) -> int:
    paths = [Path(p) for p in a.files] or sorted(RESULTS_DIR.glob("*/*.jsonl"))
    field = {"verifier": "verdict", "bugfinder": "bugfinder_verdict"}[a.mode]
    print(report.table(paths, by_dir=a.by_dir, field=field, markdown=a.markdown))
    return 0

# ------------------------------------------------------------------ parser


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="racellm", description="LLM-based data-race analysis of SV-COMP tasks")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("models", help="list chat models offered by the endpoint")
    p.add_argument("--all", action="store_true", help="include embedding/audio models")
    p.set_defaults(fn=cmd_models)

    p = sub.add_parser("list", help="list methods, prompts and cleaners")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("ask", help="analyse one C file or benchmark task")
    p.add_argument("target", help="a .c/.i file, or a task's yml path as listed in a tasks_*.tsv manifest")
    p.add_argument("--dry-run", action="store_true", help="print the messages that would be sent; no API call")
    p.add_argument("--json", action="store_true", help="print the full record")
    p.add_argument("--log-dir", default=str(RESULTS_DIR / "ask"))
    _add_experiment_args(p)
    p.set_defaults(fn=cmd_ask)

    p = sub.add_parser("facts", help="print the extracted facts for one C file or task (no API call)")
    p.add_argument("target", help="a .c/.i file, or a task's yml path as listed in a tasks_*.tsv manifest")
    p.add_argument("--program", action="store_true", help="also print the numbered program the facts refer to")
    p.add_argument("--cleaners", default=",".join(source.DEFAULT_CLEANERS), help="as for ask")
    p.add_argument("--bench", default=str(BENCH_DIR))
    p.set_defaults(fn=cmd_facts)

    def add_batch(p):
        p.add_argument("--tasks", default="tasks_llm_smoke.tsv",
                       help="task manifest (TSV): a path, or a file name in goblint-llm/ or baseline/")
        p.add_argument("--jobs", type=int, default=4, help="tasks in flight at once")
        p.add_argument("--limit", type=int, default=None, help="run at most N not-yet-done tasks")

    p = sub.add_parser("run", help="run one model over a task manifest")
    add_batch(p)
    p.add_argument("--out", default="", help="result file (default results/llm/<manifest>/<run>.jsonl)")
    _add_experiment_args(p)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("sweep", help="run the same experiment for many models")
    add_batch(p)
    p.add_argument("--models", default="all", help="'all', ids, or globs, comma-separated (aliases skipped unless named)")
    p.add_argument("--exclude", default="", help="ids or globs to leave out, e.g. 'x-test-*'")
    p.add_argument("--baseline", nargs="*", default=[], help="Goblint result files to include in the table")
    _add_experiment_args(p, model=False)
    p.set_defaults(fn=cmd_sweep)

    p = sub.add_parser("report", help="score and compare result files")
    p.add_argument("files", nargs="*", help="JSONL result files (default: everything under results/llm/)")
    p.add_argument("--by-dir", action="store_true")
    p.add_argument("--mode", choices=("verifier", "bugfinder"), default="verifier")
    p.add_argument("--markdown", action="store_true")
    p.set_defaults(fn=cmd_report)
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return a.fn(a)
    except LLMError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyError as exc:
        print(f"error: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 1
