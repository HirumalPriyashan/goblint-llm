#!/usr/bin/env python3
"""Score one or more result files (JSONL from run_goblint.py, or the same format from your LLM tool).

SV-COMP convention: verdict "true" = no data race, "false" = data race found.
Positive class = racy (false). So:
  TP: expected false, said false   (race found)
  FN: expected false, said true    (race missed: unsound, worst case)
  FP: expected true,  said false   (false alarm)
  TN: expected true,  said true    (race-freedom proved)
  unknown / timeout / error / memout are counted as "no answer".
  Rows whose expected verdict is neither true nor false (unlabelled programs) are left out of the
  counts and the score; only their time is added.
Also prints the SV-COMP score: +2 correct true, +1 correct false, -16 wrong false, -32 wrong true.

Usage (from goblint-llm/): python3 scripts/score.py results/goblint.jsonl [results/llm/<manifest>/<run>.jsonl ...] [--by-dir] [--mode bugfinder]
  --mode bugfinder scores the "bugfinder_verdict" field (Goblint: a race warning counts as "racy").
"""
import json, sys
from collections import Counter, defaultdict


FIELD = "verdict"


def score(rows):
    all_rows = rows
    rows = [dict(r, verdict=r.get(FIELD, r["verdict"])) for r in rows if r.get("expected") in ("true", "false")]
    c = Counter()
    for r in rows:
        e, v = r["expected"], r["verdict"]
        if v not in ("true", "false"):
            c["no_answer"] += 1
        elif e == "false" and v == "false": c["TP"] += 1
        elif e == "false" and v == "true":  c["FN"] += 1
        elif e == "true" and v == "false":  c["FP"] += 1
        else:                               c["TN"] += 1
    tp, fp, fn, tn = c["TP"], c["FP"], c["FN"], c["TN"]
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn + sum(1 for r in rows if r["expected"] == "false" and r["verdict"] not in ("true", "false"))) \
        if any(r["expected"] == "false" for r in rows) else float("nan")
    svcomp = 2 * tn + 1 * tp - 16 * fp - 32 * fn
    return dict(n=len(rows), TP=tp, FN=fn, FP=fp, TN=tn, no_answer=c["no_answer"],
                precision=round(prec, 3), recall=round(rec, 3), svcomp_score=svcomp,
                time_s=round(sum(r.get("wall_s", 0) for r in all_rows), 1), unlabelled=len(all_rows) - len(rows))


def main():
    global FIELD
    argv = sys.argv[1:]
    if "--mode" in argv:
        i = argv.index("--mode")
        FIELD = {"verifier": "verdict", "bugfinder": "bugfinder_verdict"}[argv[i + 1]]
        del argv[i:i + 2]
    files = [x for x in argv if not x.startswith("--")]
    print(f"scoring field: {FIELD}")
    by_dir = "--by-dir" in sys.argv
    cols = ["n", "TP", "FN", "FP", "TN", "no_answer", "precision", "recall", "svcomp_score", "time_s"]
    print("file".ljust(36) + "".join(c.rjust(13) for c in cols))
    for fn in files:
        rows = [json.loads(l) for l in open(fn) if l.strip()]
        s = score(rows)
        print(fn[-36:].ljust(36) + "".join(str(s[c]).rjust(13) for c in cols))
        if by_dir:
            g = defaultdict(list)
            for r in rows:
                g[r["subdir"]].append(r)
            for d in sorted(g):
                s = score(g[d])
                print(("  " + d)[:36].ljust(36) + "".join(str(s[c]).rjust(13) for c in cols))


if __name__ == "__main__":
    main()
