# Instructions for coding agents

This repository is the artifact of a course report that compares Goblint (a sound static data-race analyser for
C) with RaceLLM (an LLM-based race detector with Clang facts and a review step) on 1030 SV-COMP 2026
no-data-race tasks and five real programs. `README.md` documents everything in detail; this file says what
to run, in what order, and what to check.

## Ground rules

- Do not print, log or commit `.env` or the API key. `.env` is git-ignored; `.env.example` is the template.
- The `llm` stage sends about 18,000 requests and runs for about 12 hours; the `goblint` stage runs Docker for
  about 30 minutes. Ask the user before starting either. Everything else is offline and takes minutes.
- Never write reruns into `results/`: that holds the committed results the report was written from.
  `scripts/reproduce.sh` writes reruns to `results-rerun/` (or `$RESULTS`).
- Python uses only the standard library. Do not add dependencies.

## Reproduce the report from the committed results (offline)

```bash
bash scripts/reproduce.sh check      # tools and data present? changes nothing
bash scripts/reproduce.sh analysis   # unpacks results/llm/*/logs_*.tar.xz, writes results/analysis/report_numbers.md
bash scripts/reproduce.sh report     # report/main-final.pdf (needs latexmk; skip if TeX is not installed)
python3 scripts/figure2_table1.py    # Figure 2 and Table 1 (needs clang)
```

Then compare `results/analysis/report_numbers.md` with the report. These must match exactly:

| Quantity (report location) | Value |
| --- | --- |
| Goblint, verifier view: TN / unknown / score (Table 2) | 714 / 316 / 1428 |
| Goblint, bug-finder view: TP / FP / score (Table 2) | 232 / 77 / 428 |
| One call, `step_by_step`: score (Table 2) | −1173 |
| RaceLLM, mean of 3 runs: FP / score (Table 2) | 380.3 / −5940 |
| RaceLLM without facts for the LLM: score (Table 2) | −491 |
| Hybrid with RaceLLM without facts: score (Table 2) | 733 |
| Ablation, checks + judge (run 1): score (Table 4) | −5990 |
| Real world, known races found: Goblint / RaceLLM (Table 6) | 4 / 1 |

If a number differs, the cause is in `scripts/analyze.py` or the inputs; do not edit result files to make
numbers agree.

## Rerun the experiments (online; ask first)

Needs Docker (on Apple Silicon with Rosetta emulation on), git, clang, and for the LLM runs an
OpenAI-compatible endpoint: the default is NUS SoCLaaS (`qwen3.6:35b`), reachable only from the NUS network
or VPN. Another endpoint works via `SOCLAAS_BASE_URL`, `SOCLAAS_API_KEY` and `M=<model>`, but then the
model differs from the report's.

```bash
cp .env.example .env && chmod 600 .env    # the user fills in SOCLAAS_API_KEY
bash scripts/reproduce.sh benchmarks      # ~4 GB sparse checkout of sv-benchmarks at tag svcomp26
bash scripts/reproduce.sh goblint         # -> results-rerun/goblint_*.jsonl
bash scripts/reproduce.sh llm             # -> results-rerun/llm/
bash scripts/reproduce.sh rescore         # -> results-rerun/analysis/report_numbers.md
```

Every stage resumes when rerun. Goblint's verdicts are deterministic and should match exactly. LLM verdicts
vary between runs even at temperature 0: three identical runs in the report differ by up to 5 misses and 17
false alarms before the review; RaceLLM's final scores range from −5990 to −5899. Judge a rerun against that spread, not exact equality.

## Where things are

- `racellm/`: the method. Preparation `source/cleaners.py`; facts `facts/`; prompts `prompts/templates/*.md`;
  the review `methods/verified.py`, `verify/checks.py`, `verify/judge.py`; answer schema `answer/`.
- `scripts/runner.sh`: the ten SV-COMP LLM runs and which report rows each produces.
- `scripts/analyze.py`: the `RUNS` table maps report names (r1, nojf, ...) to result files; the verdict
  functions (`unk`, `chk`, `nocex`, ...) define every re-scored variant in Table 4.
- `report/sections/*.tex`: the report text. Edit only `report/sections/`, `report/main.tex` and
  `report/refs.bib`; build with `bash report/build.sh final`.

## Design rule to keep

RaceLLM's prompts, fact extractor and checks must stay free of anything specific to SV-COMP and must not be
tuned on evaluation tasks or their labels. Fixes come from C/POSIX semantics or synthetic examples written
from scratch.
