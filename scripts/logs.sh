#!/usr/bin/env bash
# The LLM logs (every request and raw reply, ~700 MB) are committed compressed, one archive per run:
#   results/llm/<manifest>/logs_<run>.tar.xz   <->   results/llm/<manifest>/logs_<run>/
#
#   bash scripts/logs.sh unpack    extract every archive that has no directory yet (needed by scripts/analyze.py)
#   bash scripts/logs.sh pack      (re)write the archive of every log directory, e.g. after a new run
#
# The unpacked directories are git-ignored; the archives are not.
set -euo pipefail
cd "$(dirname "$0")/.."
shopt -s nullglob

case "${1:-}" in
  unpack)
    for a in results/llm/*/logs_*.tar.xz; do
      d="${a%.tar.xz}"
      if [ -d "$d" ]; then echo "exists: $d"; continue; fi
      echo "unpack: $a"
      tar -xJf "$a" -C "$(dirname "$a")"
    done ;;
  pack)
    for d in results/llm/*/logs_*/; do
      d="${d%/}"
      echo "pack: $d"
      tar -cJf "$d.tar.xz" -C "$(dirname "$d")" "$(basename "$d")"
    done ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac
