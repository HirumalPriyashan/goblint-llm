"""Comparing result files: scripts/score.py's confusion matrix and SV-COMP score, plus LLM columns
(parse/API errors, truncations, answers a review refuted, tokens, cost). Works for Goblint result files too."""

from __future__ import annotations

import importlib.util
import json
import math
from collections import defaultdict
from pathlib import Path

from racellm.config import SCORE_SCRIPT

SCORE_COLS = ["n", "TP", "FN", "FP", "TN", "no_answer", "precision", "recall", "svcomp_score"]
LLM_COLS = ["parse_err", "api_err", "truncated", "refuted", "avg_s", "tok_in", "tok_out", "cost_usd"]


def _score_module(field: str):
    spec = importlib.util.spec_from_file_location("svcomp_score", SCORE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.FIELD = field
    return module


def load_rows(path) -> list:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def summarize(rows: list, scorer) -> dict:
    s = scorer.score(rows)
    is_llm = any(r.get("tool") == "llm" for r in rows)
    if not is_llm:
        return {**s, **{c: "-" for c in LLM_COLS}, "avg_s": round(s["time_s"] / max(len(rows), 1), 2)}
    cost = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    reviews = [(r.get("notes") or {}).get("review") for r in rows]
    refuted = sum(bool(v) and v.get("outcome") == "refuted" for v in reviews) if any(reviews) else "-"
    return {**s,
            "parse_err": sum(r.get("status") == "parse_error" for r in rows),
            "api_err": sum(r.get("status") in ("api_error", "input_error") for r in rows),
            "truncated": sum(bool(r.get("truncated")) for r in rows),
            "refuted": refuted,
            "avg_s": round(s["time_s"] / max(len(rows), 1), 2),
            "tok_in": sum(r.get("prompt_tokens") or 0 for r in rows),
            "tok_out": sum(r.get("completion_tokens") or 0 for r in rows),
            "cost_usd": round(sum(cost), 4) if cost else "-"}


def _fmt(v) -> str:
    if isinstance(v, float) and math.isnan(v):
        return "-"
    return str(v)


def _label(path: Path) -> str:
    return path.stem


def table(paths: list, by_dir: bool = False, field: str = "verdict", markdown: bool = False) -> str:
    scorer = _score_module(field)
    cols = SCORE_COLS + LLM_COLS
    rows_out = []
    for p in map(Path, paths):
        rows = load_rows(p)
        rows_out.append((_label(p), summarize(rows, scorer)))
        if by_dir:
            groups = defaultdict(list)
            for r in rows:
                groups[r.get("subdir", "")].append(r)
            for d in sorted(groups):
                rows_out.append(("  " + d, summarize(groups[d], scorer)))
    if markdown:
        head = "| run | " + " | ".join(cols) + " |\n|" + "---|" * (len(cols) + 1) + "\n"
        return head + "\n".join("| " + name + " | " + " | ".join(_fmt(s[c]) for c in cols) + " |"
                                for name, s in rows_out)
    width = max([len(n) for n, _ in rows_out] + [10]) + 2
    widths = [max(len(c), *(len(_fmt(s[c])) for _, s in rows_out)) + 2 for c in cols]
    lines = [f"scoring field: {field}", "run".ljust(width) + "".join(c.rjust(w) for c, w in zip(cols, widths))]
    lines += [name.ljust(width) + "".join(_fmt(s[c]).rjust(w) for c, w in zip(cols, widths)) for name, s in rows_out]
    return "\n".join(lines)
