#!/usr/bin/env bash
# One entry point for reproducing the report. Stages (run them in this order; each says what it needs):
#
#   bash scripts/reproduce.sh check        report what is installed and present; changes nothing
#   bash scripts/reproduce.sh analysis     OFFLINE, minutes: unpack the committed LLM logs, re-score the real-world
#                                          runs and recompute every number in the report from the committed results
#                                          -> results/analysis/report_numbers.md (compare with the report)
#   bash scripts/reproduce.sh report       build report/main-final.pdf (needs TeX Live or MacTeX with latexmk)
#
#   bash scripts/reproduce.sh benchmarks   download the SV-COMP 2026 data-race tasks (git sparse checkout, ~4 GB)
#   bash scripts/reproduce.sh goblint      rerun Goblint on the 1030 tasks and the 10 real-world tasks
#                                          (Docker; ~30 min under emulation, half of it knot's two timeouts)
#   bash scripts/reproduce.sh llm          rerun the ten SV-COMP and four real-world LLM runs
#                                          (API key in .env, NUS network or VPN for SoCLaaS; ~12 h)
#   bash scripts/reproduce.sh rescore      recompute the report's numbers from $RESULTS
#                                          -> $RESULTS/analysis/report_numbers.md
#
# RESULTS defaults to results-rerun, so a rerun never mixes with (or resumes into) the committed results/.
# Reruns resume: rerunning a stage skips tasks already in $RESULTS. LLM answers vary between runs even at
# temperature 0 (report, RQ4), so a rerun matches the report's numbers only up to that noise.
set -euo pipefail
cd "$(dirname "$0")/.."
RESULTS=${RESULTS:-results-rerun}
IMAGE=$(cat baseline/goblint.image)
CONF=/opt/goblint/analyzer/share/goblint/conf/svcomp25.json

have() { command -v "$1" >/dev/null 2>&1; }
ok() { printf '  %-42s %s\n' "$1" "$2"; }

case "${1:-}" in
  check)
    echo "tools:"
    ok "python3 (3.9+, standard library only)" "$(python3 --version 2>&1 || echo MISSING)"
    ok "clang (facts; any recent version)" "$(have clang && clang --version | head -1 || echo 'MISSING: needed for grounded_facts runs')"
    ok "docker (Goblint)" "$(have docker && (docker info >/dev/null 2>&1 && echo running || echo 'installed, not running') || echo 'MISSING: needed for the goblint stage')"
    ok "latexmk or pdflatex (report)" "$(have latexmk && echo latexmk || (have pdflatex && echo pdflatex) || echo 'MISSING: needed for the report stage')"
    ok "xz-capable tar (logs)" "$(tar --version 2>&1 | head -1)"
    echo "data:"
    ok "committed results" "$([ -f results/goblint_all_t300.jsonl ] && echo present || echo MISSING)"
    n=$(ls -d results/llm/*/logs_*/ 2>/dev/null | wc -l | tr -d ' ')
    ok "unpacked LLM logs (scripts/logs.sh unpack)" "$n of $(ls results/llm/*/logs_*.tar.xz 2>/dev/null | wc -l | tr -d ' ')"
    ok "SV-COMP benchmarks" "$([ -d benchmarks/sv-benchmarks/c ] && echo present || echo 'absent: run the benchmarks stage before goblint/llm')"
    ok "real-world programs" "$([ -f benchmarks/realworld/c/knot/racy.c ] && echo present || echo MISSING)"
    ok "API key in .env" "$(grep -qE '^SOCLAAS_API_KEY=.+' .env 2>/dev/null && echo set || echo 'not set: needed for the llm stage')"
    ;;
  analysis)
    bash scripts/logs.sh unpack
    bash scripts/run_realworld.sh eval >/dev/null
    python3 scripts/analyze.py
    ;;
  report)
    bash report/build.sh final
    ;;
  benchmarks)
    bash scripts/fetch_tasks.sh svcomp26
    # the real-world programs are committed in benchmarks/realworld; this re-derives them from goblint/bench
    if [ "${REFETCH_REALWORLD:-0}" = 1 ]; then python3 scripts/realworld_setup.py; fi
    ;;
  goblint)
    [ -d benchmarks/sv-benchmarks/c ] || { echo "run: bash scripts/reproduce.sh benchmarks" >&2; exit 1; }
    docker pull --platform linux/amd64 "$IMAGE"
    python3 scripts/run_goblint.py --tasks baseline/tasks_all.tsv --out "$RESULTS/goblint_all_t300.jsonl" \
        --docker "$IMAGE" --conf "$CONF" --timeout 300 --mem-gb 4 --jobs "${JOBS:-3}"
    RESULTS="$RESULTS" bash scripts/run_realworld.sh goblint
    ;;
  llm)
    [ -d benchmarks/sv-benchmarks/c ] || { echo "run: bash scripts/reproduce.sh benchmarks" >&2; exit 1; }
    RESULTS="$RESULTS" bash scripts/runner.sh
    RESULTS="$RESULTS" bash scripts/run_realworld.sh llm
    ;;
  rescore)
    RESULTS="$RESULTS" bash scripts/run_realworld.sh eval >/dev/null
    python3 scripts/analyze.py --results "$RESULTS"
    ;;
  *) sed -n '2,22p' "$0"; exit 1 ;;
esac
