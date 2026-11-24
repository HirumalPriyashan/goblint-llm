# goblint-llm

Can a large language model find data races in C programs as well as a static analyser?

This repository compares [Goblint](https://goblint.in.tum.de/), a sound static
analyser for concurrent C, with LLMs on the **no-data-race** tasks of
[SV-COMP](https://sv-comp.sosy-lab.org/). For each task, both answer the same
question: *can this program have a data race?* Both tools write their answers
in the same format, so one script scores them side by side.

- **Goblint baseline:** `scripts/run_goblint.py` runs Goblint (in Docker) on every task.
- **LLM harness:** `racellm` sends each program to an LLM and records its verdict
  and explanation: the racing variable, the lines that access it, and why the
  accesses are or are not ordered.
- **Scoring:** `scripts/score.py` (or `python3 -m racellm report`) builds a
  confusion matrix and the SV-COMP score for any number of result files.

## Requirements

- **Python 3.9 or newer.** Only the standard library is used, so there is nothing to `pip install`.
- **Docker**, to run Goblint. On Apple Silicon, turn on Rosetta emulation in
  Docker Desktop (Settings → General) and give Docker at least 4 CPUs and 8 GB of memory.
- **git**, to download the benchmarks (about 4 GB).
- **An OpenAI-compatible chat API endpoint and key**, for the LLM side. The
  defaults in `.env.example` point to NUS SoCLaaS, which is reachable only from
  the NUS network or VPN.

## Repository layout

```
scripts/
  fetch_tasks.sh        download the SV-COMP data-race tasks (sparse git checkout)
  select_tasks.py       build task lists (manifests) from the benchmarks
  run_goblint.py        run Goblint on a manifest
  score.py              score result files
racellm/                the LLM harness (python3 -m racellm ...)
baseline/
  tasks_all.tsv         every no-data-race task (1030)
  tasks_sample.tsv      the evaluation sample (208 tasks: 102 racy, 106 race-free)
  tasks_llm_smoke.tsv   21 balanced tasks for quick model checks
  goblint.image         the exact Goblint Docker image used
  goblint.version       its version output
benchmarks/             the SV-COMP checkout goes here (git-ignored)
results/                Goblint results; LLM results go in results/llm/
tests/                  offline unit tests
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

# 2. Goblint image
docker pull --platform linux/amd64 ghcr.io/goblint/analyzer:latest

# 3. LLM endpoint: copy the example, then set SOCLAAS_API_KEY (and SOCLAAS_BASE_URL for another provider)
cp .env.example .env && chmod 600 .env

# 4. checks
python3 -m unittest discover -s tests -t .   # offline, no API calls
python3 -m racellm models                    # lists the models your key can use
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
  ghcr.io/goblint/analyzer:latest \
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
`docker run --rm --platform linux/amd64 -v "$PWD:/data" ghcr.io/goblint/analyzer:latest /data/myfile.c`.

On a whole manifest:

```bash
python3 scripts/run_goblint.py --tasks baseline/tasks_sample.tsv --out results/goblint_sample_t300.jsonl \
    --docker ghcr.io/goblint/analyzer:latest \
    --conf /opt/goblint/analyzer/share/goblint/conf/svcomp25.json \
    --timeout 300 --mem-gb 4 --jobs 3
```

The run resumes if you rerun the same command: tasks already in the output
file are skipped. Each task's full Goblint output is saved in `results/logs_<run>/`.

## Running an LLM

```bash
# what the model will receive (no API call): the cleaned, line-numbered program and the prompt
python3 -m racellm ask goblint-regression/04-mutex_03-munge_rc.yml --dry-run

# one task, or any C file on disk
python3 -m racellm ask goblint-regression/04-mutex_03-munge_rc.yml --model qwen3.6:35b
python3 -m racellm ask path/to/myfile.c --model qwen3.6:35b

# one model over a manifest
python3 -m racellm run --tasks tasks_llm_smoke.tsv --model qwen3.6:35b --jobs 6
python3 -m racellm run --tasks tasks_sample.tsv    --model qwen3.6:35b --jobs 6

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

Common options for `ask`, `run` and `sweep`:

| Option | Default | Meaning |
| --- | --- | --- |
| `--model` | `$SOCLAAS_MODEL` | model id, from `racellm models` |
| `--prompt` | `zero_shot` | prompt template: `zero_shot` or `step_by_step` |
| `--method` | `direct` | `direct` (one call) or `vote` (majority over samples: `-o samples=5`) |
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
python3 -m racellm report results/goblint_sample_t300.jsonl results/llm/tasks_sample/*.jsonl
python3 -m racellm report results/llm/tasks_sample/*.jsonl --by-dir --markdown
python3 scripts/score.py results/goblint_sample_t300.jsonl --mode bugfinder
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
- **LLM-only columns:** `parse_err` (no readable verdict), `api_err` (request
  failed) and `truncated` (the reply hit `--max-tokens`), plus time, tokens and
  cost. Check these before trusting a model's score.

To check one task across every result file:

```bash
T=goblint-regression/04-mutex_03-munge_rc.yml
jq -r --arg t "$T" 'select(.yml==$t) | [(.model // "goblint"), .expected, .verdict, .status] | @tsv' \
   results/goblint_sample_t300.jsonl results/llm/tasks_sample/*.jsonl | column -t
```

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
