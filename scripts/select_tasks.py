#!/usr/bin/env python3
"""List SV-COMP tasks whose property is no-data-race and pick a stratified sample.

Writes a TSV manifest: yml_path, input_file, expected (true/false), arch (32bit/64bit), loc, subdir.
Paths are relative to <bench>/c (e.g. pthread/fib_bench-1.yml).

Usage (from goblint-llm/; --bench defaults to benchmarks/sv-benchmarks next to this folder):
  python3 scripts/select_tasks.py --out baseline/tasks_all.tsv
  python3 scripts/select_tasks.py --out baseline/tasks_sample.tsv --max-loc 800 --per-dir 15 --seed 6215
"""
import argparse, glob, os, random, re, sys
from collections import defaultdict

PROP = "no-data-race.prp"
DEFAULT_BENCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "benchmarks", "sv-benchmarks")


def parse_yml(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    m_in = re.search(r"^input_files:\s*['\"]?([^'\"\n]+)", text, re.M)
    if not m_in:
        return None
    input_file = m_in.group(1).strip()
    expected = None
    for m in re.finditer(r"property_file:\s*(\S+)\s*\n\s*expected_verdict:\s*(true|false)", text):
        if m.group(1).endswith(PROP):
            expected = m.group(2)
    if expected is None:
        return None
    m_dm = re.search(r"data_model:\s*(\w+)", text)
    arch = "64bit" if (m_dm and m_dm.group(1) == "LP64") else "32bit"
    src = os.path.join(os.path.dirname(path), input_file)
    if not os.path.exists(src):
        return None
    with open(src, encoding="utf-8", errors="replace") as f:
        loc = sum(1 for line in f if line.strip())
    return dict(yml=os.path.abspath(path), input=os.path.abspath(src),
                expected=expected, arch=arch, loc=loc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default=os.path.normpath(DEFAULT_BENCH), help="sv-benchmarks root (default: %(default)s)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-loc", type=int, default=0, help="drop tasks above this many non-blank lines (0 = no limit)")
    ap.add_argument("--per-dir", type=int, default=0, help="max tasks per subdirectory and verdict (0 = all)")
    ap.add_argument("--seed", type=int, default=6215)
    a = ap.parse_args()

    tasks = []
    # top-level task dirs only, as the .set files list them
    for y in glob.glob(os.path.join(a.bench, "c", "*", "*.yml")):
        t = parse_yml(y)
        if t:
            cdir = os.path.abspath(os.path.join(a.bench, "c"))
            # paths are relative to <bench>/c, so results never contain host directories
            t["yml"] = os.path.relpath(t["yml"], cdir)
            t["input"] = os.path.relpath(t["input"], cdir)
            t["subdir"] = os.path.dirname(t["yml"])
            tasks.append(t)
    if a.max_loc:
        tasks = [t for t in tasks if t["loc"] <= a.max_loc]

    if a.per_dir:
        rng = random.Random(a.seed)
        groups = defaultdict(list)
        for t in tasks:
            groups[(t["subdir"], t["expected"])].append(t)
        tasks = []
        for k in sorted(groups):
            g = sorted(groups[k], key=lambda t: t["yml"])
            rng.shuffle(g)
            tasks.extend(g[: a.per_dir])

    tasks.sort(key=lambda t: t["yml"])
    with open(a.out, "w") as f:
        f.write("yml\tinput\texpected\tarch\tloc\tsubdir\n")
        for t in tasks:
            f.write("\t".join(str(t[k]) for k in ("yml", "input", "expected", "arch", "loc", "subdir")) + "\n")

    n_true = sum(t["expected"] == "true" for t in tasks)
    print(f"{len(tasks)} tasks written to {a.out}: {n_true} race-free (true), {len(tasks) - n_true} racy (false)", file=sys.stderr)
    per = defaultdict(int)
    for t in tasks:
        per[t["subdir"]] += 1
    for d in sorted(per):
        print(f"  {d}: {per[d]}", file=sys.stderr)


if __name__ == "__main__":
    main()
