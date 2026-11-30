#!/usr/bin/env bash
# The ten LLM runs on all 1030 SV-COMP tasks behind the report (Tables 2 to 5).
# Needs the API key in .env, the benchmarks (bash scripts/fetch_tasks.sh svcomp26) and clang.
# Took about 12 hours end to end at JOBS=6 on SoCLaaS (57 hours of summed task time).
#
#   bash scripts/runner.sh                          # into results/ (resumes: tasks already there are skipped,
#                                                   #   so with the committed results this does nothing)
#   RESULTS=results-rerun bash scripts/runner.sh    # a fresh rerun; then: python3 scripts/analyze.py --results results-rerun
#
# Environment: M (model, default qwen3.6:35b), JOBS (default 6), RESULTS (default results).
set -euo pipefail
cd "$(dirname "$0")/.."

M=${M:-qwen3.6:35b}
JOBS=${JOBS:-6}
RESULTS=${RESULTS:-results}
MT=$(printf '%s' "$M" | sed -E 's/[^A-Za-z0-9_.-]+/-/g')   # the model as it appears in run names

run() {  # run <run name> <options>: one run over tasks_all.tsv, written to $RESULTS/llm/tasks_all/<run name>__<model>.jsonl
  local name=$1; shift
  python3 -m racellm run --tasks tasks_all.tsv --model "$M" --jobs "$JOBS" \
      --out "$RESULTS/llm/tasks_all/${name}__${MT}.jsonl" "$@"
}

# Prompt ladder, one call each (Table 4, rows zero_shot, step_by_step, grounded)
run direct-zero_shot-abl     --method direct --prompt zero_shot    --tag abl
run direct-step_by_step-abl  --method direct --prompt step_by_step --tag abl
run direct-grounded-abl      --method direct --prompt grounded     --tag abl

# RaceLLM: grounded_facts with the review recorded, three repeats. The grounded_facts one-call row is the first
# answer of r1; RaceLLM (unknown policy), code checks only, judge without the counterexample check, one review
# side only and no repair turn are all re-scored from these runs by scripts/analyze.py.
for i in 1 2 3; do
  run "verified-grounded_facts-r$i" --method verified --prompt grounded_facts -o policy=record --tag "r$i"
done

# The review on `grounded`: no facts in the answering prompt (the checks and the judge still get them)
run verified-grounded-abl  --method verified --prompt grounded -o policy=record --tag abl

# Variants that cannot be re-scored from the runs above
run verified-grounded_facts-refine --method verified --prompt grounded_facts -o policy=refine                       --tag refine
run verified-grounded_facts-expl   --method verified --prompt grounded_facts -o policy=record -o show_explanation=1 --tag expl
# no facts for either LLM call: only the code checks use them
run verified-grounded-abl-nojf     --method verified --prompt grounded -o policy=record -o judge_facts=0            --tag abl-nojf
