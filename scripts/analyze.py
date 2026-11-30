#!/usr/bin/env python3
"""Recompute every number in the report from the saved result files. Offline: no LLM calls, no Docker.

    python3 scripts/analyze.py                          # writes results/analysis/report_numbers.{md,json}
    python3 scripts/analyze.py --results results-rerun  # the same for a fresh rerun (see scripts/reproduce.sh)

Inputs (all in the repository; unpack the LLM logs first with `bash scripts/logs.sh unpack`):
  results/goblint_all_t300.jsonl, results/logs_goblint_all_t300/     Goblint on the 1030 SV-COMP tasks
  results/llm/tasks_all/<run>.jsonl and logs_<run>/                   the ten LLM runs on SV-COMP
  results/goblint_realworld_t900.jsonl, results/llm/tasks_realworld/  the real-world runs
  results/analysis/realworld/reports.tsv                              from `bash scripts/run_realworld.sh eval`

The output is organised by report section and table; every value is labelled with what it means.
Verdicts use SV-COMP's convention: "false" = racy (race found), "true" = race-free, anything else = no answer.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_ap = argparse.ArgumentParser(description="Recompute every number in the report from the saved result files (offline).")
_ap.add_argument("--results", default=str(ROOT / "results"),
                 help="results directory with the layout of results/ (default: results/; e.g. a fresh rerun)")
_ap.add_argument("--out", default=None, help="output directory (default: <results>/analysis)")
ARGS = _ap.parse_args()
RES = Path(ARGS.results).resolve()
LLM = RES / "llm" / "tasks_all"
MODEL = "qwen3.6-35b"

# report name -> run file stem (results/llm/tasks_all/<stem>__qwen3.6-35b.jsonl); see scripts/runner.sh
RUNS = {
    "zero_shot": "direct-zero_shot-abl",
    "step_by_step": "direct-step_by_step-abl",
    "grounded": "direct-grounded-abl",
    "r1": "verified-grounded_facts-r1",          # RaceLLM, record policy, three repeats
    "r2": "verified-grounded_facts-r2",
    "r3": "verified-grounded_facts-r3",
    "expl": "verified-grounded_facts-expl",      # judge sees the explanation
    "refine": "verified-grounded_facts-refine",  # refine policy
    "gr_rev": "verified-grounded-abl",           # review on `grounded` (no facts in the answering prompt)
    "nojf": "verified-grounded-abl-nojf",        # ... and no facts in the judge's prompt either
}
REPEATS = ("r1", "r2", "r3")
NONE_FOUND = "Synchronization and atomic operations:\n- none found"


# ---------------------------------------------------------------------------------------- loading

def load_jsonl(path: Path) -> dict:
    rows = {}
    with open(path) as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                rows[r["yml"]] = r
    return rows


def need(path: Path, hint: str) -> Path:
    if not path.exists():
        sys.exit(f"missing {path}: {hint}")
    return path


G = load_jsonl(need(RES / "goblint_all_t300.jsonl", "the Goblint results are part of the repository"))
R = {k: load_jsonl(need(LLM / f"{v}__{MODEL}.jsonl", "the LLM results are part of the repository"))
     for k, v in RUNS.items()}
T = sorted(G)
for k in R:
    assert sorted(R[k]) == T, f"{k}: {len(R[k])} tasks, expected the same {len(T)} as Goblint"

_LOGS: dict = {}


def log(k: str, t: str) -> dict:
    key = (k, t)
    if key not in _LOGS:
        p = LLM / R[k][t]["log"]
        need(p, "unpack the LLM logs with: bash scripts/logs.sh unpack")
        with open(p) as f:
            _LOGS[key] = json.load(f)
    return _LOGS[key]


def prompt_parts(k: str, t: str) -> tuple:
    """(prepared program, text after it) of the first request: the facts block follows the program."""
    u = log(k, t)["calls"][0]["messages"][-1]["content"]
    a = u.find("```c")
    b = u.find("```", a + 4)
    return u[a + 4:b], u[b:]


# ---------------------------------------------------------------------------------------- verdicts

def rev(r):
    return (r.get("notes") or {}).get("review") or {}


def rec(r):            # the answer as recorded (record policy: the review does not change it)
    return r["verdict"]


def unk(r):            # unknown policy: a refuted answer becomes unknown  (= RaceLLM)
    return "unknown" if rev(r).get("outcome") == "refuted" else r["verdict"]


def chk(r):            # code checks only
    rv = rev(r)
    return "unknown" if rv.get("verdict") == "race" and (rv.get("checks") or {}).get("status") == "refuted" else r["verdict"]


def unk_race(r):       # review race answers only
    return "unknown" if rev(r).get("outcome") == "refuted" and rev(r).get("verdict") == "race" else r["verdict"]


def unk_norace(r):     # review no_race answers only
    return "unknown" if rev(r).get("outcome") == "refuted" and rev(r).get("verdict") == "no_race" else r["verdict"]


def nocex(r):          # the judge's no_race refutation counts without the counterexample check
    rv = rev(r)
    if rv.get("outcome") == "refuted":
        return "unknown"
    if rv.get("verdict") == "no_race" and (rv.get("judge") or {}).get("judgement") == "refuted":
        return "unknown"
    return r["verdict"]


def norepair(r):       # without the repair turn, a reply that needed it gives no answer
    return "unknown" if (r.get("notes") or {}).get("repairs", 0) > 0 else unk(r)


def bug(r):            # Goblint's bug-finder view: a race warning counts as racy
    return r["bugfinder_verdict"]


def first_answer_unknown(r):  # refine run: what the unknown policy would have done after the first review
    n = r.get("notes") or {}
    first = (n.get("earlier_reviews") or [n.get("review") or {}])[0]
    return "unknown" if first.get("outcome") == "refuted" else r["verdict"]


# ---------------------------------------------------------------------------------------- scoring

PTS = {("true", "true"): 2, ("false", "false"): 1, ("true", "false"): -16, ("false", "true"): -32}


def pts(e, v):
    return PTS.get((e, v), 0)


def correct(e, v):
    return v in ("true", "false") and v == e


def cls(e, v):
    if v not in ("true", "false"):
        return "NA"
    if e == "false":
        return "TP" if v == "false" else "FN"
    return "TN" if v == "true" else "FP"


def score(rows, f, tasks=None):
    tasks = T if tasks is None else tasks
    c = Counter(cls(rows[t]["expected"], f(rows[t])) for t in tasks)
    s = sum(pts(rows[t]["expected"], f(rows[t])) for t in tasks)
    P = sum(rows[t]["expected"] == "false" for t in tasks)
    tp, fp = c["TP"], c["FP"]
    return dict(TP=tp, FN=c["FN"], FP=fp, TN=c["TN"], NA=c["NA"], score=s, n=len(tasks), racy=P,
                prec=round(tp / (tp + fp), 3) if tp + fp else None, rec=round(tp / P, 3) if P else None)


def mcnemar(a, fa, b, fb, tasks=None):
    """Exact two-sided McNemar test on per-task correctness: [a right & b wrong, a wrong & b right, p]."""
    tasks = T if tasks is None else tasks
    x = sum(1 for t in tasks if correct(a[t]["expected"], fa(a[t])) and not correct(b[t]["expected"], fb(b[t])))
    y = sum(1 for t in tasks if not correct(a[t]["expected"], fa(a[t])) and correct(b[t]["expected"], fb(b[t])))
    n = x + y
    if n == 0:
        return [x, y, 1.0]
    p = 2 * sum(math.comb(n, i) for i in range(min(x, y) + 1)) / 2 ** n
    return [x, y, min(1.0, p)]


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = run
    return adj


def med(xs):
    return statistics.median(xs)


def p90(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(0.9 * len(xs)))]


def rng(xs, fmt="{}"):
    lo, hi = min(xs), max(xs)
    return fmt.format(lo) if lo == hi else f"{fmt.format(lo)}–{fmt.format(hi)}"


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "–"


# ---------------------------------------------------------------------------------------- output

OUT: dict = {}
MD: list = []


def section(title):
    MD.append(f"\n## {title}\n")


def put(key, value, label=None):
    OUT[key] = value
    MD.append(f"- {label or key}: **{value}**" if not isinstance(value, (dict, list)) else
              f"- {label or key}: `{json.dumps(value, default=str)}`")


def table(header, rows):
    MD.append("| " + " | ".join(header) + " |")
    MD.append("|" + "---|" * len(header))
    for r in rows:
        MD.append("| " + " | ".join("" if x is None else str(x) for x in r) + " |")
    MD.append("")


def fmt_p(p):
    if p is None:
        return "--"
    if p < 1e-6:
        return "<1e-6"
    if p < 1e-3:
        return f"<1e-{int(-math.ceil(math.log10(p)))}"   # the smallest power of ten above p
    return f"{p:.2f}"


# ================================================================================ Setup (Section 4)
section("Setup: subjects (Section 4, Table 3 totals)")
racy = [t for t in T if G[t]["expected"] == "false"]
free = [t for t in T if G[t]["expected"] == "true"]
put("tasks", len(T), "tasks")
put("racy", len(racy), "racy tasks")
put("race_free", len(free), "race-free tasks")
put("directories", len({G[t]["subdir"] for t in T}), "directories")
locs = [G[t]["loc"] for t in T]
put("loc_median", med(locs), "non-blank lines before preparation, median")
put("loc_p90", p90(locs), "... 90th percentile")
put("loc_max", max(locs), "... largest")
prep_lines = []
for t in T:
    prog = log("r1", t)["program"]
    prep_lines.append(sum(1 for line in prog.split("\n") if re.sub(r"^\s*\d+\|", "", line).strip()))
put("prepared_median", med(prep_lines), "non-blank lines after preparation, median (Threats)")

# ================================================================================ RQ1: Table 2 (main)
section("RQ1: Table 2 (main results)")


def first_call_stats(k, t):
    """The first answer of a verified run (answer + repair turns): calls, latency, prompt and completion tokens."""
    r = R[k][t]
    n = 1 + (r.get("notes") or {}).get("repairs", 0)
    calls = log(k, t)["calls"][:n]
    return (n, sum(c["completion"].get("latency_s", 0) for c in calls),
            sum(c["completion"]["usage"]["prompt_tokens"] for c in calls),
            sum(c["completion"]["usage"]["completion_tokens"] for c in calls))


und = [t for t in T if G[t]["verdict"] not in ("true", "false")]        # Goblint's undecided tasks
proved = [t for t in T if G[t]["verdict"] == "true"]
fa1 = {t: first_call_stats("r1", t) for t in T}


def hybrid(k, f):
    return lambda r: r["verdict"] if r["verdict"] in ("true", "false") else f(R[k][r["yml"]])


def row(name, s, calls, time):
    return [name, s["TP"], s["FN"], s["FP"], s["TN"], s["NA"],
            "--" if s["prec"] is None else f"{s['prec']:.2f}", f"{s['rec']:.2f}", s["score"], calls, time]


main_rows = []
gv, gb = score(G, rec), score(G, bug)
gt = med([G[t]["wall_s"] for t in T])
main_rows.append(row("Goblint, verifier view", gv, "--", f"{gt:.2f}"))
main_rows.append(row("Goblint, bug-finder view", gb, "--", f"{gt:.2f}"))
for k in ("zero_shot", "step_by_step"):
    main_rows.append(row(f"One call, {k}", score(R[k], rec), med([R[k][t]["calls"] for t in T]),
                         f"{med([R[k][t]['wall_s'] for t in T]):.1f}"))
main_rows.append(row("One call, grounded_facts (first answer of r1)", score(R["r1"], rec),
                     med([fa1[t][0] for t in T]), f"{med([fa1[t][1] for t in T]):.1f}"))
per_run = {k: score(R[k], unk) for k in REPEATS}
mean = {x: round(sum(per_run[k][x] for k in REPEATS) / 3, 1) for x in ("TP", "FN", "FP", "TN", "NA", "score")}
mean["score"] = round(mean["score"])
mean_prec = sum(per_run[k]["prec"] for k in REPEATS) / 3
mean_rec = sum(per_run[k]["rec"] for k in REPEATS) / 3
main_rows.append(["RaceLLM (unknown policy), mean of 3", mean["TP"], mean["FN"], mean["FP"], mean["TN"], mean["NA"],
                  f"{mean_prec:.2f}", f"{mean_rec:.2f}", mean["score"],
                  med([R[k][t]["calls"] for k in REPEATS for t in T]),
                  f"{med([R[k][t]['wall_s'] for k in REPEATS for t in T]):.1f}"])
main_rows.append(row("RaceLLM, refine policy", score(R["refine"], rec), med([R["refine"][t]["calls"] for t in T]),
                     f"{med([R['refine'][t]['wall_s'] for t in T]):.1f}"))
main_rows.append(row("RaceLLM without facts for the LLM", score(R["nojf"], unk), med([R["nojf"][t]["calls"] for t in T]),
                     f"{med([R['nojf'][t]['wall_s'] for t in T]):.1f}"))
hyb = {k: score(G, hybrid(k, unk)) for k in REPEATS}
hmean = {x: round(sum(hyb[k][x] for k in REPEATS) / 3, 1) for x in ("TP", "FN", "FP", "TN", "NA", "score")}
main_rows.append(["Hybrid (Goblint, then RaceLLM on its unknowns), mean of 3", hmean["TP"], hmean["FN"], hmean["FP"],
                  f"{len(proved)}+{round(hmean['TN'] - len(proved), 1)}", hmean["NA"],
                  f"{sum(hyb[k]['prec'] for k in REPEATS) / 3:.2f}", f"{sum(hyb[k]['rec'] for k in REPEATS) / 3:.2f}",
                  round(hmean["score"]), med([R[k][t]["calls"] for k in REPEATS for t in und]),
                  f"{med([R[k][t]['wall_s'] for k in REPEATS for t in und]):.1f}"])
hn = score(G, hybrid("nojf", unk))
main_rows.append(["Hybrid with RaceLLM without facts for the LLM", hn["TP"], hn["FN"], hn["FP"],
                  f"{len(proved)}+{hn['TN'] - len(proved)}", hn["NA"], f"{hn['prec']:.2f}", f"{hn['rec']:.2f}", hn["score"],
                  med([R["nojf"][t]["calls"] for t in und]), f"{med([R['nojf'][t]['wall_s'] for t in und]):.1f}"])
table(["Approach", "TP", "FN", "FP", "TN", "NA", "Prec", "Rec", "Score", "LLM calls (median)", "Time s (median)"], main_rows)
OUT["table_main"] = main_rows
gstat = Counter(G[t]["status"] for t in T)
put("goblint_status", dict(gstat), "Goblint task statuses")
put("goblint_bug_NA_breakdown", dict(Counter(G[t]["status"] for t in T if bug(G[t]) not in ("true", "false"))),
    "Goblint bug-finder view: statuses of the tasks with no answer")
put("racellm_score_per_run", {k: per_run[k]["score"] for k in REPEATS}, "RaceLLM score per run")

# ================================================================================ Table 3: by directory
section("Table 3: tasks by directory")
dirs = defaultdict(Counter)
for t in T:
    d, e = G[t]["subdir"], G[t]["expected"]
    c = dirs[d]
    c["n"] += 1
    c["racy"] += e == "false"
    c["free"] += e == "true"
    c["TN"] += G[t]["verdict"] == "true"
    c["unk"] += G[t]["verdict"] not in ("true", "false")
    c["FP"] += e == "true" and bug(G[t]) == "false"
    c["racellm_ok"] += correct(e, unk(R["r1"][t]))
    c["sbs_ok"] += correct(e, rec(R["step_by_step"][t]))
cols = ("n", "racy", "free", "TN", "unk", "FP", "racellm_ok", "sbs_ok")
bd = [[d] + [dirs[d][x] for x in cols] for d in sorted(dirs)]
bd.append(["Total"] + [sum(dirs[d][x] for d in dirs) for x in cols])
table(["Directory", "n", "racy", "free", "Goblint TN", "Goblint unk.", "Goblint FP (bug)", "RaceLLM r1 correct",
       "step_by_step correct"], bd)
OUT["table_bydir"] = bd

# ================================================================================ RQ1 text
section("RQ1: text")
for k in REPEATS:
    s = per_run[k]
    s_first = score(R[k], rec)
    OUT[f"rq1_{k}"] = dict(
        racy_TP=s["TP"], racy_FN=s["FN"], racy_NA=sum(unk(R[k][t]) not in ("true", "false") for t in racy),
        proved_TN=sum(unk(R[k][t]) == "true" for t in proved), proved_FP=sum(unk(R[k][t]) == "false" for t in proved),
        undec_free_TN=sum(unk(R[k][t]) == "true" for t in und if G[t]["expected"] == "true"),
        undec_free_FP=sum(unk(R[k][t]) == "false" for t in und if G[t]["expected"] == "true"),
        FP=s["FP"], prec=s["prec"], rec=s["rec"], first_FP=s_first["FP"], first_rec=s_first["rec"],
        review_FP_removed=s_first["FP"] - s["FP"], review_FN_removed=s_first["FN"] - s["FN"],
        review_TP_lost=s_first["TP"] - s["TP"], NA=s["NA"])
for x in ("racy_TP", "racy_FN", "racy_NA", "proved_TN", "proved_FP", "undec_free_TN", "undec_free_FP", "FP", "prec", "rec",
          "first_FP", "first_rec", "review_FP_removed", "review_FN_removed", "review_TP_lost", "NA"):
    put(f"rq1_range_{x}", rng([OUT[f"rq1_{k}"][x] for k in REPEATS]), f"RaceLLM over the 3 runs: {x}")
put("n_goblint_proved", len(proved), "tasks Goblint proves race-free")
put("n_goblint_undecided_free", sum(G[t]["expected"] == "true" for t in und), "race-free tasks Goblint leaves undecided")
for k in ("zero_shot", "step_by_step", "grounded"):
    fp = score(R[k], rec)["FP"]
    put(f"race_on_free_{k}", f"{fp} ({pct(fp, len(free))})", f"{k}: race answers on race-free tasks")
for k in REPEATS:
    fp = score(R[k], rec)["FP"]
    put(f"race_on_free_first_{k}", f"{fp} ({pct(fp, len(free))})", f"{k} first answer: race answers on race-free tasks")
sn = score(R["nojf"], unk)
put("nojf_FP_on_proved", sum(unk(R["nojf"][t]) == "false" for t in proved), "no facts for the LLM: false alarms on Goblint-proved tasks")
put("nojf_summary", dict(TP=sn["TP"], FN=sn["FN"], FP=sn["FP"], NA=sn["NA"], score=sn["score"]), "no facts for the LLM")

# ================================================================================ RQ2
section("RQ2: where each approach wins")
ov = Counter()
for t in T:
    e = G[t]["expected"]
    g, r = correct(e, bug(G[t])), correct(e, unk(R["r1"][t]))
    ov["both" if g and r else "only Goblint" if g else "only RaceLLM" if r else "neither"] += 1
put("overlap_r1_vs_goblint_bug", dict(ov), "per task vs Goblint bug-finder view (RaceLLM run 1)")
only_g = [t for t in T if correct(G[t]["expected"], bug(G[t])) and not correct(G[t]["expected"], unk(R["r1"][t]))]
put("only_goblint_wmm", sum(G[t]["subdir"] == "pthread-wmm" for t in only_g), "... 'only Goblint' tasks in pthread-wmm")
put("only_goblint_free_FP", sum(G[t]["expected"] == "true" and unk(R["r1"][t]) == "false" for t in only_g),
    "... 'only Goblint' tasks where RaceLLM raises a false alarm")
gfp = [t for t in T if G[t]["expected"] == "true" and bug(G[t]) == "false"]
put("goblint_FP", len(gfp), "Goblint bug-finder false alarms")
put("goblint_FP_racellm_TN", rng([sum(unk(R[k][t]) == "true" for t in gfp) for k in REPEATS]), "... RaceLLM correct")
put("goblint_FP_racellm_FP", rng([sum(unk(R[k][t]) == "false" for t in gfp) for k in REPEATS]), "... RaceLLM repeats the alarm")
for k in ("step_by_step", "zero_shot"):
    put(f"goblint_FP_{k}_TN", sum(rec(R[k][t]) == "true" for t in gfp), f"... {k} correct")
put("goblint_FP_nojf_TN", sum(unk(R["nojf"][t]) == "true" for t in gfp), "... no facts for the LLM correct")
put("goblint_FP_nojf_FP", sum(unk(R["nojf"][t]) == "false" for t in gfp), "... no facts for the LLM repeats")


def goblint_vars(t):
    p = RES / G[t]["log"]
    out = set()
    if p.exists():
        for line in open(p, errors="replace"):
            m = re.search(r"\[Warning\]\[Race\] Memory location (\S+)", line)
            if m:
                v = re.match(r"\(?([A-Za-z_]\w*)", m.group(1))
                out.add(v.group(1) if v else m.group(1))
    return out


def base_var(v):
    m = re.match(r"[\*&\(\s]*([A-Za-z_]\w*)", v or "")
    return m.group(1) if m else None


agree = Counter()
for t in T:
    r = R["r1"][t]
    if r["expected"] == "false" and unk(r) == "false":
        gvars = goblint_vars(t)
        cvars = {base_var(x.get("variable")) for x in (r.get("answer") or {}).get("races", [])}
        agree["Goblint names no variable" if not gvars else "agree" if cvars & gvars else "differ"] += 1
put("variable_agreement_r1_TP", dict(agree), "run 1 true positives: cited variable vs Goblint warning")

# ================================================================================ RQ3: Table 4 (ablation)
section("RQ3: Table 4 (ablation, reference = RaceLLM run 1)")
REF = (R["r1"], unk)
ABL = [("zero_shot", R["zero_shot"], rec), ("step_by_step", R["step_by_step"], rec), ("grounded", R["grounded"], rec),
       ("grounded_facts", R["r1"], rec),
       ("code checks only", R["r1"], chk), ("checks + judge (RaceLLM)", R["r1"], unk),
       ("judge, no counterexample check", R["r1"], nocex), ("review race answers only", R["r1"], unk_race),
       ("review no_race only", R["r1"], unk_norace), ("no repair turn", R["r1"], norepair),
       ("judge sees explanation (run)", R["expl"], unk), ("refine policy (run)", R["refine"], rec),
       ("no facts in prompt (run)", R["gr_rev"], unk), ("no facts for LLM (run)", R["nojf"], unk)]
abl = []
for name, rows, f in ABL:
    s = score(rows, f)
    mc = None if name.startswith("checks + judge") else mcnemar(rows, f, *REF)
    abl.append([name, s, mc])
adj = iter(holm([a[2][2] for a in abl if a[2] is not None]))
abl_rows = []
for name, s, mc in abl:
    p = None if mc is None else next(adj)
    abl_rows.append([name, s["TP"], s["FN"], s["FP"], s["TN"], s["NA"], s["score"], fmt_p(p),
                     "" if mc is None else f"{mc[0]}/{mc[1]}, raw p={mc[2]:.2g}"])
table(["Variant", "TP", "FN", "FP", "TN", "NA", "Score", "p (Holm)", "discordant (variant right/ref right)"], abl_rows)
OUT["table_ablation"] = abl_rows

section("RQ3: prompt layers")
firsts = {k: score(R[k], rec) for k in REPEATS}
gr = score(R["grounded"], rec)
put("facts_first_TP", rng([firsts[k]["TP"] for k in REPEATS]), "grounded_facts first answers over 3 repeats: TP")
put("facts_first_FP", rng([firsts[k]["FP"] for k in REPEATS]), "... FP")
put("facts_first_FN", rng([firsts[k]["FN"] for k in REPEATS]), "... FN")
put("facts_first_TN", rng([firsts[k]["TN"] for k in REPEATS]), "... TN")
put("facts_add_TP", rng([firsts[k]["TP"] - gr["TP"] for k in REPEATS]), "facts vs grounded: more races found")
put("facts_add_FP", rng([firsts[k]["FP"] - gr["FP"] for k in REPEATS]), "facts vs grounded: more false alarms")

section("RQ3: facts as prompt input and as data for the review")
for k in ("grounded", "gr_rev", "nojf"):
    s = score(R[k], rec)
    put(f"first_answer_{k}", dict(TP=s["TP"], FP=s["FP"], FN=s["FN"], TN=s["TN"]), f"first answers of {k}")
for k in ("r1", "gr_rev", "nojf"):
    a, b = score(R[k], rec), score(R[k], unk)
    put(f"review_FP_{k}", f"{a['FP'] - b['FP']} of {a['FP']} ({pct(a['FP'] - b['FP'], a['FP'])}) withdrawn; {b['FP']} remain",
        f"{k}: false alarms withdrawn by the review")
    put(f"review_gain_{k}", b["score"] - a["score"], f"{k}: review gain in points (unknown - record)")
for k in ("r2", "r3", "expl"):
    put(f"review_gain_{k}", score(R[k], unk)["score"] - score(R[k], rec)["score"], f"{k}: review gain in points")
for k in ("gr_rev", "nojf"):
    ref = [t for t in T if rev(R[k][t]).get("verdict") == "no_race" and rev(R[k][t]).get("outcome") == "refuted"]
    put(f"norace_refuted_{k}", dict(n=len(ref), correct=sum(R[k][t]["expected"] == "true" for t in ref),
                                    wmm=sum(R[k][t]["subdir"] == "pthread-wmm" for t in ref)),
        f"{k}: no_race answers refuted (n, of them correct, in pthread-wmm)")
    s = score(R[k], unk)
    put(f"abstain_{k}", f"{s['NA']} ({100 * s['NA'] / len(T):.1f}%)", f"{k}: no answer after the review")
a, b = score(R["nojf"], rec), score(R["nojf"], unk)
put("nojf_FN_removed", f"{a['FN'] - b['FN']} of {a['FN']}", "no facts for the LLM: misses removed by the review")
sbs = score(R["step_by_step"], rec)
put("nojf_vs_sbs", dict(fewer_FN=sbs["FN"] - b["FN"], fewer_FP=sbs["FP"] - b["FP"], fewer_TP=sbs["TP"] - b["TP"],
                        fewer_TN=sbs["TN"] - b["TN"], correct=b["TP"] + b["TN"], sbs_correct=sbs["TP"] + sbs["TN"]),
    "no facts for the LLM vs step_by_step")
va = {t: "__VERIFIER_atomic" in prompt_parts("r1", t)[0] for t in T}
nf = {t: NONE_FOUND in prompt_parts("r1", t)[1] for t in T}
va_t = [t for t in T if va[t]]
nva_t = [t for t in T if not va[t]]
put("va_programs", len(va_t), "programs that use __VERIFIER_atomic (prepared text)")
put("nva_programs", len(nva_t), "programs that do not")
for g, tasks in (("with __VERIFIER_atomic", va_t), ("without", nva_t)):
    for k in ("r1", "gr_rev", "nojf"):
        a, b = score(R[k], rec, tasks), score(R[k], unk, tasks)
        put(f"va_split_{g}_{k}", dict(FP_after=b["FP"], FN_after=b["FN"], FP_before=a["FP"], FP_removed=a["FP"] - b["FP"]),
            f"{g}: {k}")
    for k in ("zero_shot", "step_by_step", "grounded"):
        put(f"va_split_{g}_{k}_FP", score(R[k], rec, tasks)["FP"], f"{g}: {k} false alarms")
for k in REPEATS:
    for g, tasks in (("with", va_t), ("without", nva_t)):
        a, b = score(R[k], rec, tasks), score(R[k], unk, tasks)
        OUT[f"va_{g}_{k}"] = (a["FP"] - b["FP"], a["FP"])
for g in ("with", "without"):
    put(f"review_FP_removed_va_{g}", rng([OUT[f"va_{g}_{k}"][0] for k in REPEATS]) + " of " +
        rng([OUT[f"va_{g}_{k}"][1] for k in REPEATS]) + " (" +
        rng([round(100 * OUT[f"va_{g}_{k}"][0] / OUT[f"va_{g}_{k}"][1]) for k in REPEATS]) + "%)",
        f"RaceLLM over 3 runs, programs {g} __VERIFIER_atomic: false alarms removed by the review")

# ================================================================================ RQ3: the review
section("RQ3: the review (three repeats)")
rv_stats = {}
for k in REPEATS + ("expl", "gr_rev", "nojf"):
    c = Counter()
    for t in T:
        r = R[k][t]
        rv = rev(r)
        v = rv.get("verdict")
        if v not in ("race", "no_race"):
            continue
        wrong = (v == "race") != (r["expected"] == "false")
        c[f"{v}_n"] += 1
        c[f"{v}_wrong"] += wrong
        c[f"{v}_{rv.get('outcome')}"] += 1
        if rv.get("outcome") == "refuted":
            by = "checks" if rv.get("judge") is None else "judge"
            c[f"{v}_ref"] += 1
            c[f"{v}_ref_wrong"] += wrong
            c[f"{v}_ref_{by}"] += 1
            c[f"{v}_ref_{by}_wrong"] += wrong
        if v == "no_race" and (rv.get("judge") or {}).get("judgement") == "refuted" and rv.get("outcome") != "refuted":
            c["cex_blocked"] += 1
            c["cex_blocked_claim_right"] += not wrong
    rv_stats[k] = dict(c)
OUT["review_counts"] = rv_stats
g3 = [rv_stats[k] for k in REPEATS]
put("checks_withdraw_FP_total", sum(s.get("race_ref_checks_wrong", 0) for s in g3), "code checks over 3 runs: false alarms withdrawn")
put("checks_withdraw_TP_total", sum(s.get("race_ref_checks", 0) - s.get("race_ref_checks_wrong", 0) for s in g3),
    "code checks over 3 runs: correct race answers withdrawn")
put("checks_refute_all_pairs", rng([s.get("race_ref_checks", 0) for s in g3]), "race answers whose every pair is refuted, per run")
put("race_answers_per_run", rng([s.get("race_n", 0) for s in g3]), "race answers per run")
put("judge_withdraw_FP", rng([s.get("race_ref_judge_wrong", 0) for s in g3]), "judge per run: false alarms withdrawn")
put("judge_withdraw_TP", rng([s.get("race_ref_judge", 0) - s.get("race_ref_judge_wrong", 0) for s in g3]),
    "judge per run: correct race answers withdrawn")
put("judge_withdraw_FN", rng([s.get("no_race_ref_wrong", 0) for s in g3]), "judge per run: misses withdrawn")
put("judge_withdraw_TN", rng([s.get("no_race_ref", 0) - s.get("no_race_ref_wrong", 0) for s in g3]),
    "judge per run: correct proofs withdrawn")
put("refutation_precision_race", rng([round(100 * s["race_ref_wrong"] / s["race_ref"]) for s in g3]) + "%",
    "race answers: share of refutations that are right")
put("refutation_recall_race", rng([round(100 * s["race_ref_wrong"] / s["race_wrong"]) for s in g3]) + "%",
    "race answers: share of false alarms refuted")
put("refutation_precision_norace", rng([round(100 * s["no_race_ref_wrong"] / s["no_race_ref"]) for s in g3]) + "%",
    "no_race answers: share of refutations that are right")
put("refutation_recall_norace", rng([round(100 * s["no_race_ref_wrong"] / s["no_race_wrong"]) for s in g3]) + "%",
    "no_race answers: share of misses refuted")
put("cex_blocked_total", sum(s.get("cex_blocked", 0) for s in g3), "counterexample check: judge refutations blocked over 3 runs")
put("cex_blocked_keep_proof", sum(s.get("cex_blocked_claim_right", 0) for s in g3), "... of which keep a correct proof")
put("cex_blocked_per_run", [rv_stats[k].get("cex_blocked", 0) - rv_stats[k].get("cex_blocked_claim_right", 0) for k in REPEATS],
    "... missed races kept, per run")
# code-check misfires: correct race answers refuted by the checks, and why
mis = []
for k in REPEATS:
    for t in T:
        r = R[k][t]
        rv = rev(r)
        if rv.get("verdict") == "race" and rv.get("outcome") == "refuted" and rv.get("judge") is None and r["expected"] == "false":
            reasons = sorted({re.sub(r"\d+", "N", x) for p in (rv.get("checks") or {}).get("pairs", []) for x in p.get("reasons") or []})
            mis.append(f"{k} {t}: {'; '.join(reasons)[:200]}")
OUT["check_misfires"] = mis
MD.append("- code-check misfires (correct race answers refuted by the checks):")
MD.extend(f"    - {m}" for m in mis)
# repair turn
rep = {}
for k in REPEATS:
    tasks = [t for t in T if (R[k][t].get("notes") or {}).get("repairs", 0) > 0]
    c = Counter(cls(R[k][t]["expected"], unk(R[k][t])) for t in tasks)
    rep[k] = dict(repaired=len(tasks), **c)
put("repair", rep, "replies that needed the repair turn, and their final class (unknown policy)")
put("repair_range", dict(repaired=rng([rep[k]["repaired"] for k in REPEATS]), FP=rng([rep[k].get("FP", 0) for k in REPEATS]),
                         FN=rng([rep[k].get("FN", 0) for k in REPEATS]), TN=rng([rep[k].get("TN", 0) for k in REPEATS]),
                         TP=rng([rep[k].get("TP", 0) for k in REPEATS])), "... ranges over the runs")
# judge sees the explanation
for k in REPEATS + ("expl",):
    s = rv_stats[k]
    OUT[f"upheld_{k}"] = (round(100 * s.get("race_upheld", 0) / s["race_n"], 1), round(100 * s.get("no_race_upheld", 0) / s["no_race_n"], 1))
put("upheld_race_pct", dict(expl=OUT["upheld_expl"][0], r123=[OUT[f"upheld_{k}"][0] for k in REPEATS]), "share of race answers upheld")
put("upheld_norace_pct", dict(expl=OUT["upheld_expl"][1], r123=[OUT[f"upheld_{k}"][1] for k in REPEATS]), "share of no_race answers upheld")
se = score(R["expl"], unk)
put("expl_final", dict(FP=se["FP"], FN=se["FN"]), "judge sees explanation: final false alarms and misses")

section("RQ3: refine")
RF = R["refine"]
refuted_first = [t for t in T if first_answer_unknown(RF[t]) not in ("true", "false") and RF[t]["notes"].get("earlier_reviews")]
put("refine_refuted_first", len(refuted_first), "tasks whose first answer the review refutes")
put("refine_outcomes", dict(Counter(cls(RF[t]["expected"], RF[t]["verdict"]) for t in refuted_first)), "... their final class")
ch = Counter()
for t in refuted_first:
    before = RF[t]["notes"]["earlier_reviews"][0]["verdict"]
    after = rev(RF[t]).get("verdict")
    if before != after:
        right = (after == "race") == (RF[t]["expected"] == "false")
        ch[f"{before}->{after} {'right' if right else 'wrong'}"] += 1
put("refine_changes", dict(ch), "verdict changes after the findings (right = the new verdict matches the label)")
sr = score(RF, rec)
put("refine_final", dict(TP=sr["TP"], FN=sr["FN"], FP=sr["FP"]), "refine: races found, misses, false alarms")

# ================================================================================ RQ4
section("RQ4: cost and stability")
cost = {}
for k in R:
    rows = [R[k][t] for t in T]
    cost[k] = {m: [med([r.get(f, 0) for r in rows]), p90([r.get(f, 0) for r in rows])]
               for m, f in (("calls", "calls"), ("tok_in", "prompt_tokens"), ("tok_out", "completion_tokens"), ("seconds", "wall_s"))}
cost["grounded_facts one call"] = dict(calls=[med([fa1[t][0] for t in T]), p90([fa1[t][0] for t in T])],
                                       tok_in=[med([fa1[t][2] for t in T]), p90([fa1[t][2] for t in T])],
                                       tok_out=[med([fa1[t][3] for t in T]), p90([fa1[t][3] for t in T])],
                                       seconds=[med([fa1[t][1] for t in T]), p90([fa1[t][1] for t in T])])
table(["Run", "calls med/p90", "prompt tok med/p90", "completion tok med/p90", "seconds med/p90"],
      [[k] + [f"{v[m][0]}/{v[m][1]}" for m in ("calls", "tok_in", "tok_out", "seconds")] for k, v in cost.items()])
OUT["cost"] = cost
pooled = [R[k][t] for k in REPEATS for t in T]
put("racellm_cost_pooled", dict(tok_in=med([r["prompt_tokens"] for r in pooled]), tok_out=med([r["completion_tokens"] for r in pooled]),
                                seconds=med([r["wall_s"] for r in pooled]), seconds_p90=p90([r["wall_s"] for r in pooled])),
    "RaceLLM (3 runs pooled): median prompt/completion tokens, seconds, p90 seconds")
gw = [G[t]["wall_s"] for t in T]
put("goblint_seconds", [med(gw), p90(gw)], "Goblint median / p90 seconds")
put("totals_10_runs", dict(runs=len(R), calls=sum(R[k][t]["calls"] for k in R for t in T),
                           prompt_tokens=sum(R[k][t]["prompt_tokens"] for k in R for t in T),
                           completion_tokens=sum(R[k][t]["completion_tokens"] for k in R for t in T),
                           task_hours=round(sum(R[k][t]["wall_s"] for k in R for t in T) / 3600, 1)),
    "the ten LLM runs on SV-COMP")
put("health", {k: dict(truncated=sum(bool(R[k][t].get("truncated")) for t in T),
                       errors=sum(R[k][t]["status"] != "done" or bool(R[k][t].get("error")) for t in T),
                       facts_error=sum(bool(R[k][t].get("facts_error")) for t in T)) for k in R},
    "per run: truncated replies, errors, facts errors")
same_first = sum(len({rec(R[k][t]) for k in REPEATS}) == 1 for t in T)
same_final = sum(len({unk(R[k][t]) for k in REPEATS}) == 1 for t in T)
pairs = (("r1", "r2"), ("r1", "r3"), ("r2", "r3"))
put("stable_first", f"{same_first} ({pct(same_first, len(T))})", "first answer identical in all 3 runs")
put("flips_first", rng([sum(rec(R[a][t]) != rec(R[b][t]) for t in T) for a, b in pairs]), "first-answer flips between two runs")
put("stable_final", f"{same_final} ({pct(same_final, len(T))})", "final verdict identical in all 3 runs")
put("flips_final", rng([sum(unk(R[a][t]) != unk(R[b][t]) for t in T) for a, b in pairs]), "final-verdict flips between two runs")
fs = {k: score(R[k], rec)["score"] for k in REPEATS}
put("first_scores", fs, "first-answer scores per run")
put("final_TN", rng([per_run[k]["TN"] for k in REPEATS]), "RaceLLM proofs (TN) after the review")


def first_request(k, t):
    return json.dumps(log(k, t)["calls"][0]["messages"], sort_keys=True)


same_req = sum(first_request("grounded", t) == first_request("gr_rev", t) == first_request("nojf", t) for t in T)
put("identical_first_requests", same_req, "tasks whose first request is byte-identical in grounded, gr_rev and nojf")
three = ("grounded", "gr_rev", "nojf")
put("identical_request_flips", rng([sum(rec(R[a][t]) != rec(R[b][t]) for t in T)
                                    for a, b in (("grounded", "gr_rev"), ("grounded", "nojf"), ("gr_rev", "nojf"))]),
    "verdict differences between any two of those three runs")
s3 = sum(len({rec(R[k][t]) for k in three}) == 1 for t in T)
put("identical_request_same_all3", f"{s3} ({pct(s3, len(T))})", "... same verdict in all three")
jf = Counter()
for t in T:
    n = 1 + (R["nojf"][t].get("notes") or {}).get("repairs", 0)
    for c in log("nojf", t)["calls"][n:]:
        jf["judge calls"] += 1
        jf["with facts"] += "Shared variables (globals" in json.dumps(c["messages"])
put("nojf_judge_prompts", dict(jf), "no facts for the LLM: judge prompts that contain the facts block (should be 0)")

# ================================================================================ Failure analysis (Table 5, cases)
section("Failure analysis: Table 5 and case studies (RaceLLM run 1)")
lab = Counter()
fn_dirs = Counter()
for t in T:
    r = R["r1"][t]
    e, v = r["expected"], unk(r)
    if e == "true" and v == "false":
        if va[t]:
            lab["FP atomic section"] += 1
            lab["FP atomic section, facts 'none found'"] += nf[t]
            continue
        kind = "FP"
    elif e == "false" and v == "true":
        kind = "FN"
        fn_dirs[r["subdir"]] += 1
        lab["FN in a program with __VERIFIER_atomic"] += va[t]
    else:
        continue
    x = ((r.get("answer") or {}).get("explanation") or "").lower()
    if re.search(r"\batomic", x):
        lab[f"{kind} atomic, other"] += 1
    elif re.search(r"mutex|lock", x):
        lab[f"{kind} lock"] += 1
    elif re.search(r"join|pthread_create|before .* creat|after .* join|barrier|cond|semaphore|flag", x):
        lab[f"{kind} order"] += 1
    else:
        lab[f"{kind} other"] += 1
put("failure_labels", dict(sorted(lab.items())), "labels (rules on program and explanation; FN labelled by explanation only)")
put("fn_dirs", fn_dirs.most_common(), "misses by directory")
disc = Counter()
for t in T:
    r = R["r1"][t]
    if unk(r) not in ("true", "false") and r["verdict"] in ("true", "false"):
        disc[("correct " if correct(r["expected"], r["verdict"]) else "wrong ") + ("race" if r["verdict"] == "false" else "proof")] += 1
put("review_discarded", dict(disc), "answers the review discarded")
put("va_none_found", f"{sum(nf[t] for t in va_t)} of {len(va_t)}", "facts say 'none found' in programs that use __VERIFIER_atomic")
fpva = [t for t in va_t if R["r1"][t]["expected"] == "true" and rec(R["r1"][t]) == "false"]
cite = r"none found|tool (output|lists|says|reports|does not)|the facts|facts (say|list|show|do not)"
put("va_fp_cite_tool", f"{sum(bool(re.search(cite, (R['r1'][t].get('answer') or {}).get('explanation', '') or '', re.I)) for t in fpva)} of {len(fpva)}",
    "first-answer false alarms in those programs whose explanation cites the tool")
upheld_fp = sum(1 for t in T if R["r1"][t]["expected"] == "true" and rev(R["r1"][t]).get("verdict") == "race"
                and rev(R["r1"][t]).get("outcome") != "refuted")
put("r1_fp_not_refuted", f"{upheld_fp} of {score(R['r1'], rec)['FP']}", "run 1: false alarms the review lets through")
put("r1_fp_upheld", sum(1 for t in T if R["r1"][t]["expected"] == "true" and rev(R["r1"][t]).get("verdict") == "race"
                        and rev(R["r1"][t]).get("outcome") == "upheld"), "... of which explicitly upheld")


def case(t, ks=("r1", "r2", "r3", "grounded", "nojf")):
    d = dict(expected=G[t]["expected"], goblint=G[t]["verdict"], goblint_bug=bug(G[t]))
    for k in ks:
        rv = rev(R[k][t])
        d[k] = dict(first=rec(R[k][t]), final=unk(R[k][t]), review=rv.get("outcome"),
                    checks=(rv.get("checks") or {}).get("status"), judge=(rv.get("judge") or {}).get("judgement"))
    return d


for name, t in (("a mix055.opt", "pthread-wmm/mix055.opt.yml"),
                ("b outer", "pthread-race-challenges/thread-join-counter-outer.yml"),
                ("b inner-race-4", "pthread-race-challenges/thread-join-counter-inner-race-4.yml"),
                ("c chl-word-symm", "weaver/chl-word-symm.yml"),
                ("d 04-mutex_28-base_nr", "goblint-regression/04-mutex_28-base_nr.yml")):
    if t in G:
        put(f"case_{name}", case(t), f"case ({name}) {t}")
        if name.startswith("a"):
            put("case_a_none_found", nf[t], "... facts say 'none found'")
    else:
        put(f"case_{name}", "TASK NOT FOUND", f"case ({name}) {t}")

section("Negative results")
vcall = vat = vocc = 0
for t in T:
    p = prompt_parts("r1", t)[0]
    vcall += "__VERIFIER_" in p
    vat += "__VERIFIER_atomic" in p
    vocc += len(re.findall(r"__VERIFIER_atomic\w*", p))
put("verifier_calls", vcall, "prepared programs that still call __VERIFIER_* functions")
put("verifier_atomic", vat, "... that use __VERIFIER_atomic*")
put("verifier_atomic_occurrences", vocc, "... occurrences")
wmm = [t for t in T if G[t]["subdir"] == "pthread-wmm"]
put("sbs_wmm_correct", f"{sum(correct(G[t]['expected'], rec(R['step_by_step'][t])) for t in wmm)} of {len(wmm)}",
    "step_by_step correct on pthread-wmm")
put("nojf_va_FP", dict(before=score(R["nojf"], rec, va_t)["FP"], after=score(R["nojf"], unk, va_t)["FP"]),
    "no facts for the LLM, programs with __VERIFIER_atomic: false alarms before / after the review")

# ================================================================================ Hybrid (Section 6)
section("Extension: hybrid (Goblint first)")
put("undecided", dict(n=len(und), racy=sum(G[t]["expected"] == "false" for t in und),
                      free=sum(G[t]["expected"] == "true" for t in und)), "Goblint's undecided tasks")
for k in REPEATS:
    s = score(R[k], unk, und)
    OUT[f"hyb_und_{k}"] = s
for x in ("TP", "FN", "FP", "TN", "NA"):
    put(f"hybrid_undecided_{x}", rng([OUT[f'hyb_und_{k}'][x] for k in REPEATS]), f"RaceLLM on the undecided tasks: {x}")
put("hybrid_fewer_races_than_bugfinder", rng([gb["TP"] - OUT[f"hyb_und_{k}"]["TP"] for k in REPEATS]), "races the bug finder reports that the hybrid does not")
others = {"grounded_facts one call": ("r1", rec), "zero_shot": ("zero_shot", rec), "step_by_step": ("step_by_step", rec),
          "grounded": ("grounded", rec), "refine": ("refine", rec), "review on grounded": ("gr_rev", unk), "no facts for LLM": ("nojf", unk)}
hy = {}
for name, (k, f) in others.items():
    s = score(R[k], f, und)
    hy[name] = dict(FN=s["FN"], FP=s["FP"], hybrid_score=score(G, hybrid(k, f))["score"])
put("hybrid_others", hy, "other configurations on the undecided tasks, and the hybrid's score")
put("hybrid_scores_racellm", {k: hyb[k]["score"] for k in REPEATS}, "hybrid score with RaceLLM, per run")
put("hybrid_calls_r1", sum(R["r1"][t]["calls"] for t in und), "LLM calls on the undecided tasks (run 1)")
put("hybrid_precision_undecided_wmm_weaver", dict(goblint_proves_wmm=sum(G[t]["verdict"] == "true" for t in wmm), wmm=len(wmm),
                                                  weaver_undecided=sum(1 for t in und if G[t]["subdir"] == "weaver")),
    "why the hybrid is precise: Goblint proves pthread-wmm; weaver tasks left undecided")

# ================================================================================ Real-world (Section 7)
section("Real-world programs (Table 6), RaceLLM runs scored with the unknown policy")
RW = RES / "llm" / "tasks_realworld"
RW_RUNS = [("zero_shot", "direct-zero_shot-rw"), ("s-b-s", "direct-step_by_step-rw"),
           ("RaceLLM facts", "verified-grounded_facts-rw"), ("RaceLLM no facts", "verified-grounded-abl-nojf-rw")]
reports_tsv = RES / "analysis" / "realworld" / "reports.tsv"
if not reports_tsv.exists() or not (RES / "goblint_realworld_t900.jsonl").exists():
    MD.append("(skipped: run `bash scripts/run_realworld.sh eval` first)")
else:
    lines = open(reports_tsv).read().split("\n")
    head = lines[0].split("\t")
    reps = defaultdict(list)
    for x in lines[1:]:
        if x:
            d = dict(zip(head, x.split("\t")))
            reps[(d["tool"], d["program"], d["version"])].append(d)
    progs = ["pfscan", "ctrace", "aget", "knot", "smtprc"]
    GR = load_jsonl(RES / "goblint_realworld_t900.jsonl")
    cells = {p: {} for p in progs}
    summary = {}

    def judge_rw(tool, rows, policy_unknown):
        found = still = norace = 0
        racy_n = fixed_n = 0
        for p in progs:
            out = []
            for ver in ("racy", "fixed"):
                r = rows[f"{p}/{ver}.yml"]
                v = r["verdict"] if tool.startswith("goblint") else (unk(r) if policy_unknown else r["verdict"])
                withdrawn = policy_unknown and v not in ("true", "false") and r["verdict"] in ("true", "false")
                rs = reps[(tool, p, ver)] if (tool.startswith("goblint") or v == "false") else []
                hit = any(x["known_region"] == "True" for x in rs)
                hit_var = any(x["known_region"] == "True" and x["known_variable"] == "True" for x in rs)
                if ver == "racy":
                    racy_n += len(rs)
                    found += hit_var
                    norace += v == "true"
                    mark = ("✓" if hit_var else "--(line only)" if hit else "--") + (" u" if withdrawn else "")
                    if r["status"] == "timeout":
                        mark = "t/o"
                    out.append(mark)
                else:
                    fixed_n += len(rs)
                    still += hit
                out.append(len(rs))
            cells[p][tool] = f"{out[0]} {out[1]}/{out[2]}"
        return dict(found=found, still=still, norace_on_racy=norace, racy_reports=racy_n, fixed_reports=fixed_n)

    summary["Goblint"] = judge_rw("goblint:goblint_realworld_t900", GR, False)
    summary["Goblint"]["median_s"] = med([r["wall_s"] for r in GR.values()])
    for name, stem in RW_RUNS:
        rows = load_jsonl(RW / f"{stem}__{MODEL}.jsonl")
        tool = f"{stem}__{MODEL}"
        summary[name] = judge_rw(tool, rows, stem.startswith("verified"))
        summary[name]["median_s"] = med([r["wall_s"] for r in rows.values()])
        summary[name]["median_prompt_tokens"] = med([r["prompt_tokens"] for r in rows.values()])
        if stem.startswith("verified"):
            summary[name]["reviews"] = dict(Counter("|".join(map(str, (rev(r).get("verdict"), rev(r).get("outcome"),
                                                     (rev(r).get("checks") or {}).get("status")))) for r in rows.values()))
    tools = ["goblint:goblint_realworld_t900"] + [f"{s}__{MODEL}" for _, s in RW_RUNS]
    table(["Program", "Goblint"] + [n for n, _ in RW_RUNS], [[p] + [cells[p][t] for t in tools] for p in progs])
    table(["", "Goblint"] + [n for n, _ in RW_RUNS],
          [[m] + [summary[n].get(m) for n in ["Goblint"] + [x for x, _ in RW_RUNS]]
           for m in ("found", "still", "norace_on_racy", "racy_reports", "fixed_reports", "median_s", "median_prompt_tokens")])
    OUT["realworld"] = summary
    for n in summary:
        if "reviews" in summary[n]:
            put(f"rw_reviews_{n}", summary[n]["reviews"], f"{n}: (claim, outcome, checks) counts")
    put("rw_goblint_seconds", {f"{y.split('/')[0]}/{y.split('/')[1][:-4]}": r["wall_s"] for y, r in sorted(GR.items())},
        "Goblint seconds per real-world task")
    put("rw_lines", {p: sum(1 for line in open(ROOT / "benchmarks" / "realworld" / "c" / p / "racy.c", errors="replace") if line.strip())
                     for p in progs}, "non-blank lines of each racy version")
    triage = RES / "analysis" / "realworld" / "triage.tsv"
    lines = open(triage).read().split("\n")
    head = lines[0].split("\t")
    rows = [dict(zip(head, x.split("\t"))) for x in lines[1:] if x]
    away = [r for r in rows if r["known_race"] != "yes"]
    put("rw_unlabelled_reports", dict(distinct=len(away),
                                      goblint_only=sum(all(x.startswith("goblint:") for x in r["tools"].split(",")) for r in away)),
        "distinct reports away from the known races in triage.tsv (all runs, record policy), and how many only Goblint makes")

# ---------------------------------------------------------------------------------------- write
out = Path(ARGS.out) if ARGS.out else RES / "analysis"
out.mkdir(parents=True, exist_ok=True)
(out / "report_numbers.json").write_text(json.dumps(OUT, indent=1, default=str) + "\n")
(out / "report_numbers.md").write_text("# Numbers in the report, recomputed from results/\n\nWritten by scripts/analyze.py.\n"
                                       + "\n".join(MD) + "\n")
print(f"wrote {out / 'report_numbers.md'} and {out / 'report_numbers.json'}")
