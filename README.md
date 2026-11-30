# goblint-llm

Can a large language model find data races in C programs as well as a static analyser?

This is the artifact of the CS6215 (NUS, Fall 2026) project report *A Neuro-symbolic Data-Race Detector for C
Compared with Goblint* ([report/main-final.pdf](report/main-final.pdf), LaTeX source in [report/](report/)). It compares [Goblint](https://goblint.in.tum.de/) 2.9.0, a sound static
analyser for concurrent C, with **RaceLLM**, the neuro-symbolic race detector designed for this study, on all
1030 **no-data-race** tasks of [SV-COMP 2026](https://sv-comp.sosy-lab.org/) and on five real programs with a
known race. For each task, both answer the same question: *can this program have a data race?* Both tools write
their answers in the same format, so one script scores them side by side.

- **Goblint baseline:** `scripts/run_goblint.py` runs Goblint (in Docker, pinned image in `baseline/goblint.image`)
  on every task.
- **RaceLLM:** the `racellm` package prepares each program, extracts syntactic facts with Clang, asks an LLM for
  an answer backed by line-level evidence, and reviews it with code checks and a second LLM call (the judge).
  The prompts are in `racellm/prompts/templates/`.
- **Scoring:** `scripts/score.py` (or `python3 -m racellm report`) builds a confusion matrix and the SV-COMP score
  for any number of result files.
- **Analysis:** `scripts/analyze.py` recomputes every number in the report from the committed results.

**Agents** (Claude Code, Codex, ...): start with [AGENTS.md](AGENTS.md).

## Reproducing the report

Every result the report uses is committed in `results/` (the LLM logs as one `.tar.xz` per run). From them,
without Docker, benchmarks or an API key, in about a minute:

```bash
bash scripts/reproduce.sh check      # what is installed and present; changes nothing
bash scripts/reproduce.sh analysis   # unpack the logs, recompute every number -> results/analysis/report_numbers.md
bash scripts/reproduce.sh report     # build the PDF -> report/main-final.pdf (needs TeX Live / MacTeX)
python3 scripts/figure2_table1.py    # Figure 2 (the facts) and Table 1 (code checks) on the example program
```

`results/analysis/report_numbers.md` is organised by report section: it has Tables 2 to 6 row by row and every
number quoted in the text, each with a label saying what it counts.

To rerun the experiments themselves (Docker, the SV-COMP benchmarks and an LLM API key; about 13 hours):

```bash
bash scripts/reproduce.sh benchmarks   # SV-COMP 2026 data-race tasks, git sparse checkout (~4 GB)
bash scripts/reproduce.sh goblint      # Goblint on 1030 + 10 tasks           -> results-rerun/
bash scripts/reproduce.sh llm          # the ten SV-COMP and four real-world LLM runs -> results-rerun/llm/
bash scripts/reproduce.sh rescore      # the report's numbers for the rerun   -> results-rerun/analysis/report_numbers.md
```

Reruns go to `results-rerun/` (set `RESULTS=` to change it), never into the committed `results/`, and resume
if interrupted. Goblint is deterministic, so its numbers should match exactly (its times will not). LLM answers
vary between runs even at temperature 0 (the report measures this in RQ4: three identical runs differ by up to
5 misses and 17 false alarms), so a rerun matches the LLM numbers only up to that noise.
`scripts/runner.sh` lists the ten SV-COMP runs and which report rows each one produces.

## Requirements

- **Python 3.9 or newer.** Only the standard library is used, so there is nothing to `pip install`.
- **A TeX distribution with `latexmk`** (TeX Live or MacTeX), only to build the report.
- **Docker**, to run Goblint. On Apple Silicon, turn on Rosetta emulation in
  Docker Desktop (Settings → General) and give Docker at least 4 CPUs and 8 GB of memory.
- **git**, to download the benchmarks (about 4 GB).
- **clang**, for the facts (the `grounded_facts` prompt and the `verified` method's code checks;
  `RACELLM_CLANG` picks another binary). The report's runs used Apple clang 21.0.
- **An OpenAI-compatible chat API endpoint and key**, for the LLM side. The
  defaults in `.env.example` point to NUS SoCLaaS, which is reachable only from
  the NUS network or VPN.

## Repository layout

```
AGENTS.md               instructions for coding agents (CLAUDE.md points to it)
report/                 the report: main.tex, sections/*.tex, refs.bib, build.sh, main-final.pdf
scripts/
  reproduce.sh          one entry point: check, analysis, report, benchmarks, goblint, llm, rescore
  analyze.py            recompute every number in the report from results/ (offline)
  figure2_table1.py     the report's Figure 2 and Table 1, on scripts/examples/figure2.c (offline, needs clang)
  logs.sh               pack / unpack the LLM logs (results/llm/*/logs_<run>.tar.xz)
  runner.sh             the ten LLM runs on SV-COMP behind Tables 2 to 5
  fetch_tasks.sh        download the SV-COMP data-race tasks (sparse git checkout)
  select_tasks.py       build task lists (manifests) from the benchmarks
  run_goblint.py        run Goblint on a manifest
  score.py              score result files
  realworld_setup.py    prepare the real-world programs (racy + fixed versions, ground truth)
  realworld_eval.py     score Goblint and LLM runs on them; write the labelling sheet
  run_realworld.sh      the real-world steps in order (setup, goblint, llm, eval)
racellm/                RaceLLM and the LLM harness (python3 -m racellm ...)
  source/               program preparation (cleaners)
  facts/                Clang-based syntactic facts
  prompts/templates/    every prompt, as Markdown templates
  methods/              direct, vote and verified (answer, then review)
  verify/               code checks and the judge
  answer/               the JSON answer schema and its parser
  llm/                  the OpenAI-compatible chat client (settings from .env)
baseline/
  tasks_all.tsv         every no-data-race task of SV-COMP 2026 (1030: 236 racy, 794 race-free); the report uses this
  tasks_sample.tsv      an earlier 208-task sample (102 racy), not used in the report
  tasks_llm_smoke.tsv   20 tasks (15 racy) to check that a model and the pipeline work; not a held-out set
  tasks_smoke.tsv       5 racy tasks to check that Goblint runs
  tasks_realworld.tsv   the real-world tasks (5 programs x racy/fixed), written by realworld_setup.py
  realworld_truth.tsv   where each program's known race is, in each version's lines
  goblint.image         the exact Goblint Docker image used (by digest)
  goblint.version       its version output
benchmarks/
  sv-benchmarks/        the SV-COMP checkout (git-ignored; scripts/fetch_tasks.sh)
  goblint-bench/        the goblint/bench checkout the real-world programs come from (git-ignored; realworld_setup.py)
  realworld/            the prepared real-world programs (committed; SOURCE.txt says where they come from)
results/
  goblint_all_t300.jsonl, logs_goblint_all_t300/        Goblint on the 1030 tasks (300 s limit)
  goblint_realworld_t900.jsonl, logs_goblint_realworld_t900/   Goblint on the real-world programs (900 s)
  llm/tasks_all/<run>.jsonl, <run>.run.json, logs_<run>.tar.xz  the ten LLM runs on SV-COMP
  llm/tasks_realworld/...                               the four LLM runs on the real-world programs
  analysis/report_numbers.md, .json                     every number in the report (scripts/analyze.py)
  analysis/realworld/                                   real-world scoring (scripts/run_realworld.sh eval)
  goblint_sample_t300.jsonl, smoke.jsonl                earlier Goblint runs, not used in the report
```

A manifest is a TSV file with one task per line:
`yml  input  expected  arch  loc  subdir`. Paths are relative to
`benchmarks/sv-benchmarks/c`. `expected` is `false` if the program is racy and
`true` if it is race-free, following SV-COMP's convention.

## Setup

```bash
git clone <this-repo-url> goblint-llm
cd goblint-llm

# 1. benchmarks: only the data-race task directories of SV-COMP 2026
bash scripts/fetch_tasks.sh svcomp26

# 2. Goblint image: the exact one the report used (Goblint 2.9.0)
docker pull --platform linux/amd64 "$(cat baseline/goblint.image)"

# 3. LLM endpoint: copy the example, then set SOCLAAS_API_KEY (and SOCLAAS_BASE_URL for another provider)
cp .env.example .env && chmod 600 .env

# 4. checks
bash scripts/reproduce.sh check                                            # offline
python3 -m racellm ask goblint-regression/04-mutex_03-munge_rc.yml --dry-run   # offline: the exact prompt
python3 -m racellm models                                                  # online: the models your key can use
```

The task lists in `baseline/` are already built for `svcomp26`. To rebuild them,
for example for another SV-COMP tag:

```bash
python3 scripts/select_tasks.py --out baseline/tasks_all.tsv
python3 scripts/select_tasks.py --out baseline/tasks_sample.tsv --max-loc 800 --per-dir 15 --seed 6215
```

## Running Goblint

On one file, directly in Docker (the file path is relative to `benchmarks/sv-benchmarks/c`):

```bash
docker run --rm --platform linux/amd64 \
  -v "$PWD/benchmarks/sv-benchmarks/c:/sv/c:ro" -w /sv/c \
  "$(cat baseline/goblint.image)" \
  --conf /opt/goblint/analyzer/share/goblint/conf/svcomp25.json \
  --set ana.specification properties/no-data-race.prp \
  --set exp.architecture 32bit \
  --set goblint-dir /tmp/.goblint \
  goblint-regression/04-mutex_03-munge_rc.c
```

- **For a `.c` file**, add `--set pre.enabled true` so system headers are
  preprocessed. Leave it out for `.i` files, which are already preprocessed.
- **Set `exp.architecture`** to the task's `arch` column in the manifest.

For a C file of your own, a plain run is enough:
`docker run --rm --platform linux/amd64 -v "$PWD:/data" "$(cat baseline/goblint.image)" /data/myfile.c`.

On a whole manifest (this is the report's run; `reproduce.sh goblint` does the same into `results-rerun/`):

```bash
python3 scripts/run_goblint.py --tasks baseline/tasks_all.tsv --out results/goblint_all_t300.jsonl \
    --docker "$(cat baseline/goblint.image)" \
    --conf /opt/goblint/analyzer/share/goblint/conf/svcomp25.json \
    --timeout 300 --mem-gb 4 --jobs 3
```

This is Goblint's SV-COMP 2025 configuration as a single run; its SV-COMP 2026 entry instead runs a sequence of
six configurations (`conf/svcomp26/`), which this runner does not drive.

The run resumes if you rerun the same command: tasks already in the output
file are skipped. Each task's full Goblint output is saved in `results/logs_<run>/`.

## Running an LLM

```bash
# what the model will receive (no API call): the cleaned, line-numbered program and the prompt
python3 -m racellm ask goblint-regression/04-mutex_03-munge_rc.yml --dry-run

# one task, or any C file on disk
python3 -m racellm ask goblint-regression/04-mutex_03-munge_rc.yml --model qwen3.6:35b
python3 -m racellm ask path/to/myfile.c --model qwen3.6:35b

# one model over a manifest (the report's runs are in scripts/runner.sh)
python3 -m racellm run --tasks tasks_llm_smoke.tsv --model qwen3.6:35b --jobs 6
python3 -m racellm run --tasks tasks_all.tsv       --model qwen3.6:35b --jobs 6 --method verified --prompt grounded_facts

# many models on the same tasks, with Goblint in the table
python3 -m racellm sweep --tasks tasks_sample.tsv --models all --jobs 6 \
    --baseline results/goblint_sample_t300.jsonl
```

- **`ask`** takes a task (its `.yml` path as listed in a manifest) or a path to
  a `.c` or `.i` file. A task also gives the expected answer and the architecture.
- **`--tasks`** takes a path, or just a manifest's file name, which is looked up
  in the repository root and then in `baseline/`.
- **`run` and `sweep` resume** when rerun. Tasks that failed with an API error
  are retried. A model that fails 5 times in a row is stopped, and a sweep moves
  on to the next model.

Before a model sees a program, comments, `#line` markers, libc declarations and
file names are removed, so nothing hints at the answer. `--dry-run` shows
exactly what is sent.

The `grounded_facts` prompt also gives the model facts that clang reads off the program:
threads and where they start and are joined, which functions each thread runs, the shared
variables with every line that reads or writes them by name, and the lock, wait and atomic
calls. They use the line numbers the model sees. To see them without an API call:

```bash
python3 -m racellm facts path/to/myfile.c --program
```

If clang can't read a program, the model gets it without facts and the record's
`facts_error` says why.

### Checking the answer: `--method verified`

`verified` asks like `direct`, then reviews the answer before accepting it:

1. **Code checks** (no API call) test each racing pair the model claims against the facts and
   the program text. They refute a pair when a line isn't in the program or isn't in the
   claimed function, the line doesn't access the variable, both accesses only read, the
   variable is a local whose address is never taken or is thread-local, both accesses are
   atomic, or both lines run only in the main thread. Anything the tool can't see (accesses
   through pointers, calls through function pointers) is "can't tell", never a refutation.
   Locks and create/join order are not checked.
2. **A judge** (one more LLM call) tries to refute the answer. For a race answer it looks for
   what orders the claimed pairs; for a no_race answer it looks for a missed race and must list
   it, and that pair is code-checked before it counts. By default the judge sees the claim but
   not the answer's explanation. If the code checks already refute every pair, the judge is
   not asked.

The outcome is `refuted`, `upheld`, `unsure` or `not_reviewed` (unknown answers). Options:

| Option | Default | Meaning |
| --- | --- | --- |
| `-o policy=` | `record` | `record`: keep the answer, store the review; `unknown`: a refuted answer becomes unknown; `refine`: tell the model what was found and let it answer again (`-o rounds=1`), unknown if still refuted |
| `-o judge=` | `1` | `0`: code checks only, no extra call |
| `-o judge_model=` | the run's model | another model to judge |
| `-o show_explanation=` | `0` | `1`: the judge also sees the answer's explanation |
| `-o judge_facts=` | `1` | `0`: leave the facts out of the judge's prompt (the code checks still use them) |
| `-o repair=` | `1` | follow-up turns allowed when a reply is not the requested JSON |

```bash
python3 -m racellm run --tasks tasks_sample.tsv --model qwen3.6:35b --method verified -o policy=unknown
```

The record's `notes.review` holds every check and the judge's reply, and `notes.original_verdict`
holds the verdict before a policy changed it. The report's `refuted` column counts refuted
answers. `cost_usd` prices every call at the price the model list reports, including a `judge_model`'s;
SoCLaaS itself charges nothing, so it is not a real cost.

The report's RaceLLM is `--method verified --prompt grounded_facts` scored with the `unknown` policy. Its runs
use `policy=record`, so that one run gives every review variant; `scripts/analyze.py` applies the policies.

Common options for `ask`, `run` and `sweep`:

| Option | Default | Meaning |
| --- | --- | --- |
| `--model` | `$SOCLAAS_MODEL` | model id, from `racellm models` |
| `--prompt` | `zero_shot` | prompt template: `zero_shot`, `step_by_step`, `grounded` or `grounded_facts` |
| `--method` | `direct` | `direct` (one call), `vote` (majority over samples: `-o samples=5`) or `verified` (answer, then review it) |
| `--temperature` | `0.0` | |
| `--max-tokens` | `8192` | reply budget; for reasoning models it includes the reasoning |
| `--reasoning-effort` | none | e.g. `low` or `high`, sent only to models that support it |
| `--tag` | | label added to the run name, so variants don't overwrite each other |

Run `python3 -m racellm list` to see every method, prompt and cleaner, and
`python3 -m racellm <command> --help` for all options.

Results go to `results/llm/<manifest>/<run>.jsonl`. Next to each one are
`<run>.run.json`, which records the settings, and `logs_<run>/`, with the exact
program, every request and every raw reply for each task. Line numbers in an
explanation refer to the program in that log.

## Scoring and comparing

```bash
python3 -m racellm report results/goblint_all_t300.jsonl results/llm/tasks_all/*.jsonl
python3 -m racellm report results/llm/tasks_all/*.jsonl --by-dir --markdown
python3 scripts/score.py results/goblint_all_t300.jsonl --mode bugfinder
```

The positive class is "racy".

| | Expected racy | Expected race-free |
| --- | --- | --- |
| **Said racy** | TP (+1) | FP (−16) |
| **Said race-free** | FN (−32) | TN (+2) |

The numbers in brackets are SV-COMP points, so a missed race costs the most.
`unknown`, timeouts and errors count as no answer and score 0.

- **`--mode bugfinder`** scores Goblint's `bugfinder_verdict` (a race warning
  counts as racy). For LLM runs both modes give the same numbers.
- **LLM-only columns:** `parse_err` (the reply was rejected because it was not the
  requested JSON; the record's `error` and `notes.rejected` say why), `api_err` (request
  failed) and `truncated` (the reply hit `--max-tokens`), plus time, tokens and
  cost. Check these before trusting a model's score.
- **Verified runs are scored on the answer they recorded.** The report's runs use `policy=record`, so
  `report` gives the first answer (for run 1, −7163: Table 2's `grounded_facts` one-call row), and its
  `refuted` column counts the answers the review refuted. RaceLLM's own rows (the `unknown` policy) and
  the re-scored variants of Table 4 come from `scripts/analyze.py`.

To check one task across every result file:

```bash
T=goblint-regression/04-mutex_03-munge_rc.yml
jq -r --arg t "$T" 'select(.yml==$t) | [input_filename, .expected, .verdict, .status] | @tsv' \
   results/goblint_all_t300.jsonl results/llm/tasks_all/*.jsonl | column -t
```

## Real-world programs

Five pthreads programs from Goblint's own benchmark collection
([goblint/bench](https://github.com/goblint/bench), directory `race-synthetic/`, pinned commit in
`scripts/realworld_setup.py`): pfscan (file scanner), ctrace (tracing library), aget (download
accelerator), knot (web server) and smtprc (SMTP relay scanner), 1.3k to 5.7k non-blank lines each. Every
program comes in two versions:

- **racy**: one known race at known lines. In pfscan, ctrace and knot it was injected by commenting
  out a lock pair; in aget and smtprc it is in the shipped program.
- **fixed**: the same file with the collection's patch applied, which locks those lines.

Whole-program verdicts mean little on real code (most real programs have some race), so the
evaluation asks whether each tool reports the **known** race in the racy version, and whether it
stops reporting it in the fixed version. Every other report goes to a sheet for labelling by hand.

```bash
bash scripts/run_realworld.sh setup     # fetch the programs; write baseline/tasks_realworld.tsv and realworld_truth.tsv
bash scripts/run_realworld.sh goblint   # Goblint, same image and configuration as on SV-COMP, 900 s timeout
bash scripts/run_realworld.sh llm       # zero_shot, step_by_step, RaceLLM and RaceLLM without facts (M=<model>)
bash scripts/run_realworld.sh eval      # -> results/analysis/realworld/
```

Every step resumes. `RESULTS=results-rerun` writes to another results directory (the default is `results/`,
where the committed runs are, so rerunning a step there skips every task).

`eval` writes `summary.md` (known race found / still reported after the fix, reports per version,
time and tokens; for the verified runs it uses the recorded answer, while the report's Table 6 applies the
`unknown` policy, which `scripts/analyze.py` does), `per_task.tsv`, `reports.tsv` (every reported race with its lines in the source
file) and `triage.tsv`. To get each tool's precision, copy `triage.tsv` to `triage_labels.tsv`, fill
the `label` column with `race`, `benign`, `false` or `unsure`, and run `eval` again; labels carry
over when more runs are added. A sixth program, ypbind, is available
(`python3 scripts/realworld_setup.py --programs pfscan,ctrace,aget,knot,smtprc,ypbind`) but its
ground truth is uncertain (see its `basis` in the truth file).

LLM line numbers refer to the cleaned program the model saw; `realworld_eval.py` maps them back to
the source file and counts cited lines that are not in the program.

## Result format

Each task is one JSON line. These fields are shared by Goblint and LLM results:

```json
{"yml": "goblint-regression/04-mutex_03-munge_rc.yml", "subdir": "goblint-regression",
 "expected": "false", "verdict": "false", "bugfinder_verdict": "false",
 "status": "done", "wall_s": 6.1, "loc": 27, "log": "logs_<run>/goblint-regression__04-mutex_03-munge_rc.json"}
```

LLM results add `model`, `method`, `prompt`, `answer` (verdict, confidence,
explanation and racing accesses), token counts and cost. Goblint results add
`race_warnings`, `unsafe_locations` and `returncode`.
