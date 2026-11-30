#!/usr/bin/env bash
# Evaluate Goblint and the LLM methods on the real-world programs.
#
#   bash scripts/run_realworld.sh setup     # fetch programs, write task list + ground truth (offline after the fetch)
#   bash scripts/run_realworld.sh goblint   # Goblint in Docker (needs Docker Desktop running)
#   bash scripts/run_realworld.sh llm       # LLM runs (needs the VPN and the API key)
#   bash scripts/run_realworld.sh eval      # score everything found in results/ (offline)
#   bash scripts/run_realworld.sh all       # the four steps in order
#
# Environment: M (model, default qwen3.6:35b), JOBS (default 2), TAG (run tag, default rw),
#   RESULTS (results directory, default results; e.g. results-rerun for a fresh rerun).
# Every step resumes: rerunning skips tasks that are already in the result files.
set -euo pipefail
cd "$(dirname "$0")/.."

M=${M:-qwen3.6:35b}
JOBS=${JOBS:-2}
TAG=${TAG:-rw}
RESULTS=${RESULTS:-results}
MT=$(printf '%s' "$M" | sed -E 's/[^A-Za-z0-9_.-]+/-/g')   # the model as it appears in run names
GOBLINT_OUT=$RESULTS/goblint_realworld_t900.jsonl

setup() {
  python3 scripts/realworld_setup.py            # default: pfscan ctrace aget knot smtprc
}

goblint() {
  # Same image and configuration as on SV-COMP; a longer timeout, as these programs are 1.3k-5.8k lines.
  python3 scripts/run_goblint.py --tasks baseline/tasks_realworld.tsv --bench benchmarks/realworld \
      --out "$GOBLINT_OUT" --docker "$(cat baseline/goblint.image)" \
      --conf /opt/goblint/analyzer/share/goblint/conf/svcomp25.json \
      --timeout 900 --mem-gb 6 --jobs "$JOBS"
}

llm() {
  # The same methods as on SV-COMP: the plain prompt, and the final method.
  local R="python3 -m racellm run --tasks tasks_realworld.tsv --bench benchmarks/realworld --model $M --jobs $JOBS"
  local D="$RESULTS/llm/tasks_realworld"
  $R --method direct   --prompt zero_shot                        --tag "$TAG" --out "$D/direct-zero_shot-${TAG}__$MT.jsonl"
  $R --method direct   --prompt step_by_step                     --tag "$TAG" --out "$D/direct-step_by_step-${TAG}__$MT.jsonl"
  $R --method verified --prompt grounded_facts -o policy=record  --tag "$TAG" --out "$D/verified-grounded_facts-${TAG}__$MT.jsonl"
  $R --method verified --prompt grounded -o policy=record -o judge_facts=0 --tag abl-nojf-rw \
     --out "$D/verified-grounded-abl-nojf-rw__$MT.jsonl"
}

evaluate() {
  shopt -s nullglob
  local llm_files=("$RESULTS"/llm/tasks_realworld/*.jsonl)
  local goblint_files=()
  [ -f "$GOBLINT_OUT" ] && goblint_files=("$GOBLINT_OUT")
  local labels=()
  [ -f "$RESULTS/analysis/realworld/triage_labels.tsv" ] && labels=(--labels "$RESULTS/analysis/realworld/triage_labels.tsv")
  # ${a[@]+"${a[@]}"}: empty arrays are fine under set -u in bash 3.2 (macOS)
  local all=(${goblint_files[@]+"${goblint_files[@]}"} ${llm_files[@]+"${llm_files[@]}"})
  if [ ${#all[@]} -eq 0 ]; then
    echo "no results yet: run the goblint and/or llm steps first"; exit 1
  fi
  python3 scripts/realworld_eval.py --goblint ${goblint_files[@]+"${goblint_files[@]}"} \
      --llm ${llm_files[@]+"${llm_files[@]}"} --out "$RESULTS/analysis/realworld" ${labels[@]+"${labels[@]}"}
  # task-level view (racy versions are labelled racy; fixed versions are unlabelled and left out)
  python3 -m racellm report "${all[@]}" --mode bugfinder
}

case "${1:-}" in
  setup) setup ;;
  goblint) goblint ;;
  llm) llm ;;
  eval) evaluate ;;
  all) setup; goblint; llm; evaluate ;;
  *) sed -n '2,11p' "$0"; exit 1 ;;
esac
