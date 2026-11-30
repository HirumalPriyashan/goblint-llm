#!/usr/bin/env python3
"""Prepare the real-world subjects: pthreads programs from Goblint's benchmark collection, each in a
racy and a fixed version, with the known race's location as ground truth.

Source: https://github.com/goblint/bench at a pinned commit, directory race-synthetic/. Each program
there is one CIL-merged C file (<p>_comb.c) plus a patch (<p>_comb.patch) that adds locking. The
file is the RACY version; the file with the patch applied is the FIXED version. For pfscan, ctrace
and knot the race was injected by commenting out a lock pair of the original program; for aget,
smtprc and ypbind the file is the shipped program and the patch adds a lock it lacks.

Ground truth is the KNOWN race only: the lines of the racy version that the fix puts under a lock
(REGIONS below, in racy-file line numbers, checked against the files at setup). Other races may
exist in both versions; those are labelled by hand later (scripts/realworld_eval.py writes the sheet).

`#line` directives (ypbind has them) are replaced by blank lines in both versions, so every tool
reports physical line numbers of the files as stored. Nothing else in the programs is changed.

Writes (from goblint-llm/):
  benchmarks/realworld/c/<p>/racy.c, fixed.c, racy.yml, fixed.yml, fix.patch
  benchmarks/realworld/c/properties/no-data-race.prp
  benchmarks/realworld/SOURCE.txt          repository, commit, sha256 of every file
  baseline/tasks_realworld.tsv             manifest (racy: expected false; fixed: expected unknown)
  baseline/realworld_truth.tsv             known-race regions in each version's own line numbers

Usage:
  python3 scripts/realworld_setup.py                       # default programs, fetches the bench repo
  python3 scripts/realworld_setup.py --programs pfscan,aget
  python3 scripts/realworld_setup.py --src /path/to/bench  # an existing checkout at the pinned commit
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/goblint/bench.git"
COMMIT = "10961f6d7aa69ea5acb00b05ef721efb5c25d23f"
SPARSE = ["race-synthetic", "concrat/properties"]

# Known race per program. regions: inclusive line ranges in the RACY file; variables: the shared
# variables accessed there (used as a cross-check and shown in the tables); basis: why the region
# is racy, and how sure that is.
PROGRAMS = {
    "pfscan": dict(
        about="parallel file scanner (pfscan 1.0)", origin="injected",
        regions=[(1180, 1184)], variables=["aworkers"],
        basis="lock pair of the original program commented out",
        note="main reads aworkers in its wait loop with aworker_lock removed; workers update it under the lock"),
    "ctrace": dict(
        about="multithreaded tracing library (ctrace 1.2)", origin="injected",
        regions=[(725, 730)], variables=["_hashreads"],
        basis="lock pair of the original program commented out",
        note="trc_turn_thread_on reads and increments _hashreads with _hashmutex removed"),
    "aget": dict(
        about="multithreaded HTTP download accelerator (aget 0.4)", origin="shipped",
        regions=[(1050, 1050)], variables=["bwritten"],
        basis="shipped code; the bench patch adds bwritten_mutex around the read",
        note="the SIGALRM handler reads bwritten without bwritten_mutex; download threads update it under the mutex"),
    "knot": dict(
        about="multithreaded web server (knot, Capriccio)", origin="injected",
        regions=[(1283, 1288)], variables=["g_cache_hits", "g_cache_misses"],
        basis="lock pair of the original program commented out",
        note="main's statistics loop reads and resets the cache counters with g_cache_mutex removed "
             "(the racy file also enables the cache: g_use_cache = 1, g_spawn_on_demand = 1)"),
    "smtprc": dict(
        about="SMTP open-relay scanner (smtprc 2.0.3)", origin="shipped",
        regions=[(2382, 2383), (2420, 2421)], variables=["cur_threads"],
        basis="shipped code; worker threads update o.cur_threads under the mutex, these reads are outside it",
        note="start_scan reads o.cur_threads after releasing main_thread_count_mutex (debug call, verbose fprintf); "
             "the bench patch also re-locks at the end of the loop, so its fixed version locks twice per iteration"),
    "ypbind": dict(
        about="NIS binding daemon (ypbind-mt)", origin="shipped",
        regions=[(5221, 5233)], variables=["domainlist", "max_domains"],
        basis="UNCERTAIN: shipped code with comment markers; the region runs under domainlock, a user-level "
              "rwlock (pthread_rdwr_wlock_np), so whether it races depends on that lock",
        note="get_entry initialises the new domainlist entry without search_lock"),
}
DEFAULT = ["pfscan", "ctrace", "aget", "knot", "smtprc"]      # ypbind: ground truth uncertain (see basis)

YML = """format_version: '2.0'

input_files: '{input}'

properties:
  - property_file: ../properties/no-data-race.prp{verdict}

options:
  language: C
  data_model: LP64
"""


# ---------------------------------------------------------------------- fetching

def fetch(dest: Path) -> Path:
    """Sparse, shallow checkout of the bench repo at COMMIT (reused if already there)."""
    if (dest / ".git").is_dir():
        head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if head == COMMIT:
            return dest
        raise SystemExit(f"{dest} is a checkout at {head[:10]}, not {COMMIT[:10]}; remove it or pass --src")
    dest.mkdir(parents=True, exist_ok=True)
    for cmd in (["git", "init", "-q"], ["git", "remote", "add", "origin", REPO],
                ["git", "sparse-checkout", "set", *SPARSE],
                ["git", "fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", COMMIT],
                ["git", "checkout", "-q", "FETCH_HEAD"]):
        subprocess.run(cmd, cwd=dest, check=True, capture_output=cmd[1] == "sparse-checkout")
    return dest


# ---------------------------------------------------------------------- patching

def parse_patch(text: str) -> list:
    """Hunks of a unified diff: [(old_start, [(tag, line), ...])], tag in ' ', '-', '+'."""
    hunks, lines, i = [], text.split("\n"), 0
    head = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
    while i < len(lines):
        m = head.match(lines[i])
        if not m:
            i += 1
            continue
        old_n = int(m.group(2) or 1)
        new_n = int(m.group(4) or 1)
        body, i = [], i + 1
        while (old_n > 0 or new_n > 0) and i < len(lines):
            raw = lines[i]
            i += 1
            if raw.startswith("\\"):           # "\ No newline at end of file"
                continue
            tag, content = (raw[0], raw[1:]) if raw else (" ", "")
            if tag not in " -+":
                raise ValueError(f"bad hunk line: {raw!r}")
            body.append((tag, content))
            old_n -= tag in " -"
            new_n -= tag in " +"
        hunks.append((int(m.group(1)), body))
    return hunks


def apply_patch(text: str, patch: str) -> str:
    """Apply a unified diff exactly (context must match; a hunk may sit up to 200 lines from where
    its header says, in case earlier hunks shifted). Raises ValueError if a hunk does not apply."""
    lines = text.split("\n")
    out, pos = [], 0
    for old_start, body in parse_patch(patch):
        old = [c for t, c in body if t in " -"]
        new = [c for t, c in body if t in " +"]
        want = max(old_start - 1, pos)
        found = None
        for delta in range(0, 201):
            for at in (want + delta, want - delta):
                if pos <= at <= len(lines) - len(old) and lines[at:at + len(old)] == old:
                    found = at
                    break
            if found is not None:
                break
        if found is None:
            raise ValueError(f"hunk at line {old_start} does not apply")
        out += lines[pos:found] + new
        pos = found + len(old)
    return "\n".join(out + lines[pos:])


def blank_line_directives(text: str) -> tuple:
    """Replace `#line N` / `# N "file"` lines by empty lines (line count unchanged)."""
    pat = re.compile(r"^[ \t]*#[ \t]*(line[ \t]+)?\d+\b.*$")
    lines = text.split("\n")
    n = 0
    for i, line in enumerate(lines):
        if pat.match(line):
            lines[i], n = "", n + 1
    return "\n".join(lines), n


def line_mapping(a: str, b: str) -> dict:
    """{line of a: line of b} (1-based) for lines the two texts share."""
    sm = difflib.SequenceMatcher(None, a.split("\n"), b.split("\n"), autojunk=False)
    return {i + k + 1: j + k + 1 for i, j, n in sm.get_matching_blocks() for k in range(n)}


def map_regions(regions: list, mapping: dict) -> list:
    """Regions of file a in file b's lines: the span of the region lines both files share."""
    out = []
    for lo, hi in regions:
        hit = [mapping[x] for x in range(lo, hi + 1) if x in mapping]
        if not hit:
            raise ValueError(f"region {lo}-{hi} has no line in common with the fixed version")
        out.append((min(hit), max(hit)))
    return out


# ---------------------------------------------------------------------- main

def check_regions(name: str, text: str, regions: list, variables: list) -> None:
    lines = text.split("\n")
    for lo, hi in regions:
        if not (1 <= lo <= hi <= len(lines)):
            raise SystemExit(f"{name}: region {lo}-{hi} is outside the file ({len(lines)} lines)")
        chunk = "\n".join(lines[lo - 1:hi])
        if not any(re.search(rf"\b{re.escape(v)}\b", chunk) for v in variables):
            raise SystemExit(f"{name}: region {lo}-{hi} mentions none of {variables}; wrong commit?")


def fmt_regions(regions: list) -> str:
    return ",".join(f"{lo}-{hi}" for lo, hi in regions)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--programs", default=",".join(DEFAULT), help=f"comma list from {', '.join(PROGRAMS)}")
    ap.add_argument("--src", default="", help="existing goblint/bench checkout at the pinned commit")
    ap.add_argument("--cache", default=str(ROOT / "benchmarks" / "goblint-bench"), help="where to fetch the bench repo")
    ap.add_argument("--bench", default=str(ROOT / "benchmarks" / "realworld"), help="output bench root")
    ap.add_argument("--manifest", default=str(ROOT / "baseline" / "tasks_realworld.tsv"))
    ap.add_argument("--truth", default=str(ROOT / "baseline" / "realworld_truth.tsv"))
    a = ap.parse_args()

    names = [p.strip() for p in a.programs.split(",") if p.strip()]
    unknown = [p for p in names if p not in PROGRAMS]
    if unknown:
        raise SystemExit(f"unknown program(s) {unknown}; choose from {', '.join(PROGRAMS)}")
    src = Path(a.src).expanduser() if a.src else fetch(Path(a.cache))
    bench, cdir = Path(a.bench), Path(a.bench) / "c"
    (cdir / "properties").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src / "concrat" / "properties" / "no-data-race.prp", cdir / "properties" / "no-data-race.prp")

    tasks, truth, sums = [], [], []
    for name in names:
        info = PROGRAMS[name]
        racy = (src / "race-synthetic" / f"{name}_comb.c").read_text(encoding="utf-8", errors="replace")
        patch = (src / "race-synthetic" / f"{name}_comb.patch").read_text(encoding="utf-8", errors="replace")
        try:
            fixed = apply_patch(racy, patch)
        except ValueError as exc:
            raise SystemExit(f"{name}: {exc}")
        racy, n_racy = blank_line_directives(racy)
        fixed, _ = blank_line_directives(fixed)
        check_regions(name, racy, info["regions"], info["variables"])
        fixed_regions = map_regions(info["regions"], line_mapping(racy, fixed))
        d = cdir / name
        d.mkdir(parents=True, exist_ok=True)
        for version, text, expected in (("racy", racy, "false"), ("fixed", fixed, "unknown")):
            (d / f"{version}.c").write_text(text, encoding="utf-8")
            verdict = "\n    expected_verdict: false" if expected == "false" else ""
            (d / f"{version}.yml").write_text(YML.format(input=f"{version}.c", verdict=verdict), encoding="utf-8")
            loc = sum(1 for line in text.split("\n") if line.strip())
            tasks.append((f"{name}/{version}.yml", f"{name}/{version}.c", expected, "64bit", loc, name))
            regions = info["regions"] if version == "racy" else fixed_regions
            truth.append((f"{name}/{version}.yml", name, version, info["origin"], fmt_regions(regions),
                          ",".join(info["variables"]), info["about"], info["basis"], info["note"]))
            sums.append(f"{sha256(d / f'{version}.c')}  c/{name}/{version}.c")
        (d / "fix.patch").write_text(patch, encoding="utf-8")
        extra = f", {n_racy} #line directives blanked" if n_racy else ""
        print(f"{name:8} racy {len(racy.splitlines()):6} lines, known race at {fmt_regions(info['regions'])}; "
              f"fixed: same race at {fmt_regions(fixed_regions)}{extra}")

    with open(a.manifest, "w") as f:
        f.write("yml\tinput\texpected\tarch\tloc\tsubdir\n")
        f.writelines("\t".join(map(str, t)) + "\n" for t in tasks)
    with open(a.truth, "w") as f:
        f.write("yml\tprogram\tversion\torigin\tregions\tvariables\tabout\tbasis\tnote\n")
        f.writelines("\t".join(t) + "\n" for t in truth)
    (bench / "SOURCE.txt").write_text(
        f"Programs from {REPO} at commit {COMMIT}, directory race-synthetic/.\n"
        "racy.c = <p>_comb.c with #line directives blanked; fixed.c = racy.c with <p>_comb.patch applied.\n"
        "Prepared by scripts/realworld_setup.py.\n\nsha256:\n" + "\n".join(sums) + "\n", encoding="utf-8")
    print(f"\n{len(tasks)} tasks -> {a.manifest}\nground truth -> {a.truth}\nfiles -> {cdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
