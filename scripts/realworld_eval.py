#!/usr/bin/env python3
"""Score Goblint and LLM runs on the real-world programs (from scripts/realworld_setup.py).

Each program has a racy version (one known race, at known lines) and a fixed version (the same
program with that race locked). Per tool and program this reports:

  found      the racy version: a reported race has an access inside the known race's lines
  var        ... and names one of the known race's variables (Goblint names heap memory by
             allocation site, so a miss here alone is not a miss)
  still      the fixed version: a reported race still has an access inside those (now locked) lines
  reports    how many races the tool reports in each version

Races a tool reports elsewhere cannot be scored automatically. They go to a labelling sheet,
triage.tsv: copy it to triage_labels.tsv, fill the `label` column (race / benign / false / unsure),
and rerun with --labels; labels are matched by program, version, variable and lines, so they carry
over when more runs are added. With labels, the summary adds each tool's precision.

Lines are physical lines of the files in benchmarks/realworld/c. Goblint reports them directly;
an LLM cites lines of the cleaned program it was shown, which are mapped back to the source
(racellm.facts.lines.line_map); cited lines that do not map are counted as invalid.

Usage (from goblint-llm/):
  python3 scripts/realworld_eval.py --goblint results/goblint_realworld_t900.jsonl \\
      --llm results/llm/tasks_realworld/*.jsonl --out results/analysis/realworld
  ... --labels results/analysis/realworld/triage_labels.tsv
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from racellm.facts.lines import line_map  # noqa: E402

LABELS = ("race", "benign", "false", "unsure")


# ---------------------------------------------------------------------- inputs

@dataclass
class Truth:
    yml: str
    program: str
    version: str              # racy / fixed
    origin: str
    regions: list             # [(lo, hi)] in this version's lines
    variables: list
    basis: str = ""
    note: str = ""


@dataclass
class Report:
    tool: str
    yml: str
    variable: str
    lines: list = field(default_factory=list)      # source lines (None: cited line not in the program)
    kinds: list = field(default_factory=list)
    cited: list = field(default_factory=list)      # LLM only: lines as cited in the shown program


def read_tsv(path) -> list:
    rows = Path(path).read_text(encoding="utf-8").strip("\n").split("\n")
    head = rows[0].split("\t")
    return [dict(zip(head, r.split("\t"))) for r in rows[1:] if r.strip()]


def load_truth(path) -> dict:
    out = {}
    for r in read_tsv(path):
        regions = [tuple(int(x) for x in part.split("-")) for part in r["regions"].split(",") if part]
        out[r["yml"]] = Truth(r["yml"], r["program"], r["version"], r["origin"], regions,
                              [v for v in r["variables"].split(",") if v], r.get("basis", ""), r.get("note", ""))
    return out


def load_rows(path: Path) -> list:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


# ---------------------------------------------------------------------- Goblint

RACE_HEAD = re.compile(r"^\[Warning\]\[Race\] Memory location (.+?) \(race with conf\. \d+\)")
ACCESS = re.compile(r"^\s+(read|write|free|spawn|join)\b.*?with\b")
LOCATION = re.compile(r"\(([^()\s]+?):(\d+):\d+(?:-\d+:\d+)?\)")


def goblint_races(log_text: str, source: str) -> list:
    """[(memory location, [(line, kind)])] for every race warning, accesses in `source` only."""
    races, cur = [], None
    for line in log_text.split("\n"):
        m = RACE_HEAD.match(line)
        if m:
            cur = (m.group(1), [])
            races.append(cur)
            continue
        if cur is None:
            continue
        a = ACCESS.match(line)
        if not a:
            if line.strip() and not line.startswith((" ", "\t")):
                cur = None                       # the warning's access list ended
            continue
        locs = LOCATION.findall(line)
        if locs:
            path, ln = locs[-1]
            if path.lstrip("./") == source.lstrip("./"):
                cur[1].append((int(ln), a.group(1)))
    return races


# ---------------------------------------------------------------------- LLM

_NUMBERED = re.compile(r"^ *\d+\| ?")


def unnumber(program: str) -> str:
    lines = program.split("\n")
    if lines and all(_NUMBERED.match(x) for x in lines if x):
        return "\n".join(_NUMBERED.sub("", x, count=1) for x in lines)
    return program


def shown_to_source(original: str, shown: str) -> dict:
    out = {}
    for src_line, shown_line in line_map(original, shown).items():
        out.setdefault(shown_line, src_line)
    return out


# ---------------------------------------------------------------------- collecting

def reports_of(result_file: Path, rows: list, truth: dict, inputs: dict, bench: Path, tool: str) -> tuple:
    """({yml: row}, {yml: [Report]}, {yml: invalid cited lines})"""
    by_yml, reps, invalid = {}, {}, {}
    for r in rows:
        yml = r.get("yml")
        if yml not in truth:
            continue
        by_yml[yml] = r
        reps[yml], invalid[yml] = [], 0
        src_rel = inputs[yml]
        log = result_file.parent / r["log"] if r.get("log") else None
        if r.get("tool") == "llm":
            ans = r.get("answer") or {}
            if ans.get("verdict") != "race" or not log or not log.is_file():
                continue
            original = (bench / "c" / src_rel).read_text(encoding="utf-8", errors="replace")
            shown = unnumber(json.loads(log.read_text(encoding="utf-8")).get("program", ""))
            back = shown_to_source(original, shown)
            for race in ans.get("races") or []:
                rep = Report(tool, yml, str(race.get("variable") or ""))
                for acc in race.get("accesses") or []:
                    cited = acc.get("line")
                    src = back.get(cited) if isinstance(cited, int) else None
                    invalid[yml] += src is None
                    rep.lines.append(src)
                    rep.cited.append(cited)
                    rep.kinds.append(str(acc.get("kind") or ""))
                reps[yml].append(rep)
        elif log and log.is_file():
            for var, accesses in goblint_races(log.read_text(encoding="utf-8", errors="replace"), src_rel):
                if not accesses:            # every access is in another file: nothing to locate or label
                    continue
                reps[yml].append(Report(tool, yml, var, [ln for ln, _ in accesses], [k for _, k in accesses]))
    return by_yml, reps, invalid


def in_regions(rep: Report, regions: list, slack: int) -> bool:
    return any(ln is not None and lo - slack <= ln <= hi + slack for ln in rep.lines for lo, hi in regions)


def names_variable(rep: Report, variables: list) -> bool:
    return any(re.search(rf"(?<![A-Za-z0-9_]){re.escape(v)}(?![A-Za-z0-9_])", rep.variable) for v in variables)


def tool_name(path: Path, rows: list) -> str:
    return path.stem if any(r.get("tool") == "llm" for r in rows) else f"goblint:{path.stem}"


# ---------------------------------------------------------------------- output

def snippet(source_lines: list, lines: list) -> str:
    parts = []
    for ln in sorted({x for x in lines if x is not None}):
        if 1 <= ln <= len(source_lines):
            parts.append(f"{ln}: {' '.join(source_lines[ln - 1].split())[:100]}")
    return " | ".join(parts)[:400]


def triage_key(program: str, version: str, variable: str, lines: list) -> tuple:
    return (program, version, " ".join(variable.split()),
            ",".join(str(x) for x in sorted({x for x in lines if x is not None})))


def md_table(head: list, rows: list) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--goblint", nargs="*", default=[], help="Goblint result files (run_goblint.py)")
    ap.add_argument("--llm", nargs="*", default=[], help="LLM result files (racellm run)")
    ap.add_argument("--truth", default=str(ROOT / "baseline" / "realworld_truth.tsv"))
    ap.add_argument("--tasks", default=str(ROOT / "baseline" / "tasks_realworld.tsv"))
    ap.add_argument("--bench", default=str(ROOT / "benchmarks" / "realworld"))
    ap.add_argument("--out", default=str(ROOT / "results" / "analysis" / "realworld"))
    ap.add_argument("--labels", default="", help="a filled-in copy of triage.tsv")
    ap.add_argument("--slack", type=int, default=1, help="lines of slack around the known race's lines")
    a = ap.parse_args()

    truth = load_truth(a.truth)
    inputs = {r["yml"]: r["input"] for r in read_tsv(a.tasks)}
    bench, out = Path(a.bench), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    programs = sorted({t.program for t in truth.values()}, key=lambda p: [t.program for t in truth.values()].index(p))
    source = {yml: (bench / "c" / inputs[yml]).read_text(encoding="utf-8", errors="replace").split("\n")
              for yml in truth}

    tools = []                  # (name, {yml: row}, {yml: [Report]}, {yml: invalid})
    for f in [Path(x) for x in a.goblint + a.llm]:
        rows = load_rows(f)
        tools.append((tool_name(f, rows), *reports_of(f, rows, truth, inputs, bench, tool_name(f, rows))))
    if not tools:
        raise SystemExit("give at least one result file (--goblint and/or --llm)")

    labels = {}
    if a.labels and Path(a.labels).is_file():
        for r in read_tsv(a.labels):
            if r.get("label", "").strip():
                labels[(r["program"], r["version"], r["variable"], r["lines"])] = (r["label"].strip().lower(), r.get("note", ""))

    def yml_of(program, version):
        return next(t.yml for t in truth.values() if t.program == program and t.version == version)

    # ---- per program and tool
    per_task, known_rows, count_rows, cost_rows, reports_out = [], [], [], [], []
    agg = {name: {"found": 0, "var": 0, "still": 0, "racy_run": 0, "fixed_run": 0} for name, *_ in tools}
    for p in programs:
        racy, fixed = yml_of(p, "racy"), yml_of(p, "fixed")
        known, counts, costs = [p, truth[racy].origin], [p], [p]
        for name, rows, reps, invalid in tools:
            cells = []
            for yml in (racy, fixed):
                row = rows.get(yml)
                if row is None:
                    cells.append(None)
                    continue
                t = truth[yml]
                rs = reps.get(yml, [])
                hit = [r for r in rs if in_regions(r, t.regions, a.slack)]
                var = [r for r in hit if names_variable(r, t.variables)]
                cells.append(dict(row=row, n=len(rs), hit=bool(hit), var=bool(var), invalid=invalid.get(yml, 0)))
                per_task.append(dict(tool=name, yml=yml, program=p, version=t.version, status=row.get("status", ""),
                                     verdict=row.get("verdict", ""), reports=len(rs), known_hit=bool(hit),
                                     known_var=bool(var), invalid_lines=invalid.get(yml, 0),
                                     wall_s=row.get("wall_s", ""), prompt_tokens=row.get("prompt_tokens", ""),
                                     completion_tokens=row.get("completion_tokens", ""),
                                     truncated=row.get("truncated", ""), facts_error=bool(row.get("facts_error"))))
                for r in rs:
                    reports_out.append(dict(tool=name, program=p, version=t.version, variable=r.variable,
                                            lines=",".join("?" if x is None else str(x) for x in r.lines),
                                            cited=",".join(str(x) for x in r.cited), kinds=",".join(r.kinds),
                                            known_region=in_regions(r, t.regions, a.slack),
                                            known_variable=names_variable(r, t.variables)))
            c_racy, c_fixed = cells
            if c_racy:
                agg[name]["racy_run"] += 1
                agg[name]["found"] += c_racy["hit"]
                agg[name]["var"] += c_racy["hit"] and c_racy["var"]
            if c_fixed:
                agg[name]["fixed_run"] += 1
                agg[name]["still"] += c_fixed["hit"]
            known.append("not run" if not c_racy else
                         ("found" + ("" if c_racy["var"] else " (other name)") if c_racy["hit"] else "missed")
                         + ("" if not c_racy or c_racy["row"].get("status", "done") == "done"
                            else f" [{c_racy['row'].get('status')}]"))
            known.append("not run" if not c_fixed else ("still reported" if c_fixed["hit"] else "clear")
                         + ("" if c_fixed["row"].get("status", "done") == "done" else f" [{c_fixed['row'].get('status')}]"))
            counts.append(" / ".join("-" if c is None else f"{c['n']}" + (f" ({c['invalid']} bad lines)" if c["invalid"] else "")
                                     for c in cells))
            secs = sum(float(c["row"].get("wall_s") or 0) for c in cells if c)
            toks = sum(int(c["row"].get("prompt_tokens") or 0) + int(c["row"].get("completion_tokens") or 0)
                       for c in cells if c)
            verdicts = "/".join("-" if c is None else str(c["row"].get("verdict", "")) for c in cells)
            costs.append(f"{secs:.0f} s" + (f", {toks} tok" if toks else "") + f"; {verdicts}")
        known_rows.append(known)
        count_rows.append(counts)
        cost_rows.append(costs)

    names = [name for name, *_ in tools]
    known_head = ["program", "origin"] + [f"{n} ({v})" for n in names for v in ("racy", "fixed")]
    known_rows.append(["**total**", ""] + [x for n in names for x in (
        f"found {agg[n]['found']}/{agg[n]['racy_run']} ({agg[n]['var']} by name)",
        f"still reported {agg[n]['still']}/{agg[n]['fixed_run']}")])

    # ---- labelling sheet
    sheet = {}
    for r in reports_out:
        lines = [int(x) for x in r["lines"].split(",") if x and x != "?"]
        key = triage_key(r["program"], r["version"], r["variable"], lines)
        e = sheet.setdefault(key, dict(program=key[0], version=key[1], variable=key[2], lines=key[3], tools=set(),
                                       known=r["known_region"] and r["version"] == "racy",
                                       code=snippet(source[yml_of(r["program"], r["version"])], lines)))
        e["tools"].add(r["tool"])
    sheet_rows = sorted(sheet.values(), key=lambda e: (programs.index(e["program"]), e["version"] != "racy",
                                                       not e["known"], e["variable"]))
    with open(out / "triage.tsv", "w") as f:
        f.write("id\tprogram\tversion\tvariable\tlines\ttools\tknown_race\tcode\tlabel\tnote\n")
        for i, e in enumerate(sheet_rows, 1):
            lab, note = labels.get((e["program"], e["version"], e["variable"], e["lines"]), ("", ""))
            f.write("\t".join([f"R{i}", e["program"], e["version"], e["variable"], e["lines"],
                               ",".join(sorted(e["tools"])), "yes" if e["known"] else "", e["code"].replace("\t", " "),
                               lab, note]) + "\n")

    # ---- precision from labels (known-race reports count as races)
    prec_rows = []
    if labels:
        for n in names:
            c = {k: 0 for k in LABELS + ("unlabelled",)}
            for e in sheet_rows:
                if n not in e["tools"]:
                    continue
                lab = labels.get((e["program"], e["version"], e["variable"], e["lines"]), ("", ""))[0]
                lab = lab if lab in LABELS else ("race" if e["known"] else "unlabelled")
                c[lab] += 1
            judged = c["race"] + c["benign"] + c["false"]
            prec = f"{(c['race'] + c['benign']) / judged:.2f}" if judged else "-"
            prec_rows.append([n, c["race"], c["benign"], c["false"], c["unsure"], c["unlabelled"], prec])

    # ---- files
    def write_tsv(path, rows):
        if not rows:
            path.write_text("")
            return
        keys = list(rows[0])
        with open(path, "w") as f:
            f.write("\t".join(keys) + "\n")
            f.writelines("\t".join(str(r[k]) for k in keys) + "\n" for r in rows)
    write_tsv(out / "per_task.tsv", per_task)
    write_tsv(out / "reports.tsv", reports_out)

    racy_truth = [t for t in truth.values() if t.version == "racy"]
    md = ["# Real-world programs\n",
          "Ground truth (racy version; the fixed version locks these lines):\n",
          md_table(["program", "origin", "known race (lines)", "variables", "basis"],
                   [[t.program, t.origin, ",".join(f"{lo}-{hi}" for lo, hi in t.regions), ", ".join(t.variables), t.basis]
                    for t in racy_truth]),
          "\n## Known race: found in the racy version, still reported after the fix\n",
          f"found = a reported race has an access within the known lines (±{a.slack}); "
          "'other name' = not under one of the known variable names.\n",
          md_table(known_head, known_rows),
          "\n## Races reported (racy / fixed)\n",
          md_table(["program"] + names, count_rows),
          "\n## Time, tokens and verdicts (racy / fixed)\n",
          md_table(["program"] + names, cost_rows)]
    if prec_rows:
        md += ["\n## Precision of all reports, from the labelling sheet\n",
               "precision = (race + benign) / (race + benign + false); reports of the known race count as race.\n",
               md_table(["tool", "race", "benign", "false", "unsure", "unlabelled", "precision"], prec_rows)]
    else:
        md += [f"\nLabel the other reports in {out / 'triage.tsv'} (copy it to triage_labels.tsv, fill `label` with "
               f"{' / '.join(LABELS)}, rerun with --labels) to get each tool's precision."]
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\nwrote {out}/summary.md, per_task.tsv, reports.tsv, triage.tsv ({len(sheet_rows)} distinct reports)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
