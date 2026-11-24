#!/usr/bin/env bash
# Fetch only the SV-COMP data-race tasks from sv-benchmarks (sparse, shallow clone).
# Usage: scripts/fetch_tasks.sh [TAG] [DEST]
#   TAG  : sv-benchmarks tag, e.g. svcomp25 or svcomp26 (default: svcomp26)
#   DEST : clone directory (default: <goblint-llm>/benchmarks/sv-benchmarks)
# Writes the checked-out commit to DEST/sv-benchmarks.version.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TAG="${1:-svcomp26}"
DEST="${2:-$SCRIPT_DIR/../benchmarks/sv-benchmarks}"
mkdir -p "$(dirname "$DEST")"
DEST="$(cd "$(dirname "$DEST")" && pwd)/$(basename "$DEST")"
REPO="https://gitlab.com/sosy-lab/benchmarking/sv-benchmarks.git"

if [ ! -d "$DEST/.git" ]; then
  git clone --depth 1 --branch "$TAG" --filter=blob:none --sparse "$REPO" "$DEST"
fi
cd "$DEST"

# Step 1: check out only the category .set files and the property files.
git sparse-checkout set --no-cone '/c/*.set' '/c/properties/'

# Older tags had a dedicated *DataRace*.set; newer ones (e.g. svcomp26) put race tasks
# in the concurrency sets, and each task's .yml says whether no-data-race.prp applies.
SETS=$(ls c/*DataRace*.set 2>/dev/null || ls c/*Concurrency*.set 2>/dev/null || true)
if [ -z "$SETS" ]; then
  echo "No c/*DataRace*.set found. Available set files:" >&2
  ls c/*.set >&2
  exit 1
fi
echo "Using set file(s): $SETS"

# Step 2: the .set files list task globs such as 'pthread/*.yml'.
# Add each glob's directory to the sparse checkout.
DIRS=$(cat $SETS | tr -d '\r' | sed 's/#.*//' | grep -v '^\s*$' | sed -E 's#/[^/]*$##' | sort -u)
PATTERNS=("/c/*.set" "/c/properties/")
for d in $DIRS; do PATTERNS+=("/c/$d/"); done
git sparse-checkout set --no-cone "${PATTERNS[@]}"

echo "Checked out task directories:"
printf '  %s\n' $DIRS
echo "Commit: $(git rev-parse HEAD)  Tag: $TAG" | tee "$DEST/sv-benchmarks.version"
