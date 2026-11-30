#!/usr/bin/env bash
# Build the report PDF. Intermediate files go to build/; only the PDF is copied next to main.tex.
#
#   ./build.sh          draft: TODO markers shown in red          -> main.pdf
#   ./build.sh final    submission: TODO markers hidden            -> main-final.pdf
#                       (lists any \todo / \tbd still in the source first)
#   ./build.sh watch    draft, rebuilt every time a file is saved  (Ctrl-C to stop; PDF in build/)
#   ./build.sh clean    remove build/ (keeps the PDFs)
#
# Needs a TeX distribution with latexmk (MacTeX / TeX Live); falls back to pdflatex + bibtex.
# Run it from anywhere: it works in the directory it lives in.
set -euo pipefail
cd "$(dirname "$0")"
out=build

mode="${1:-draft}"
case "$mode" in
  draft) job=main;       pretex='' ;;
  final) job=main-final; pretex='\def\finalbuild{}' ;;
  watch) job=main;       pretex='' ;;
  clean)
    rm -rf "$out"
    # build files from runs before build/ existed
    rm -f ./*.aux ./*.bbl ./*.blg ./*.fdb_latexmk ./*.fls ./*.log ./*.out ./*.synctex.gz
    echo "build files removed (PDFs kept)"
    exit 0 ;;
  *) echo "usage: $0 [draft|final|watch|clean]" >&2; exit 2 ;;
esac
mkdir -p "$out"

if [ "$mode" = final ]; then
  # placeholders left in the source (comments and the definitions in main.tex don't count)
  left=$(grep -n '\\todo{\|\\tbd\b\|TODO@' main.tex sections/*.tex | grep -v 'newcommand' | grep -v '^[^:]*:[0-9]*:[[:space:]]*%' || true)
  if [ -n "$left" ]; then
    echo "warning: placeholders still in the source; they are hidden in the PDF but not filled in:"
    echo "$left" | sed 's/^/  /' | cut -c1-150
    echo
  fi
fi

log="$out/$job.log"
if command -v latexmk >/dev/null; then
  args=(-pdf -interaction=nonstopmode -halt-on-error -outdir="$out" -jobname="$job")
  [ -n "$pretex" ] && args+=(-usepretex="$pretex")
  [ "$mode" = watch ] && exec latexmk "${args[@]}" -pvc main.tex
  if ! latexmk "${args[@]}" main.tex >/dev/null 2>&1; then
    echo "build failed; the first errors from $log:" >&2
    grep -A3 '^!' "$log" | head -20 >&2
    exit 1
  fi
else
  [ "$mode" = watch ] && { echo "watch needs latexmk" >&2; exit 1; }
  run() { pdflatex -interaction=nonstopmode -halt-on-error -output-directory="$out" -jobname="$job" \
            "${pretex}\input{main.tex}" >/dev/null || { grep -A3 '^!' "$log" | head -20 >&2; exit 1; }; }
  run; (cd "$out" && BIBINPUTS="..:" BSTINPUTS="..:" bibtex "$job" >/dev/null) || true; run; run
fi
cp "$out/$job.pdf" "./$job.pdf"

# summary: pages, and anything that would look wrong in the PDF
pages=$(sed -n 's/^Output written on .*(\([0-9]*\) pages.*/\1/p' "$log" | tail -1)
overfull=$(grep -c '^Overfull \\hbox' "$log" || true)
undef=$(grep -c 'undefined on input line\|Citation .* undefined' "$log" || true)
echo "$job.pdf: ${pages:-?} pages (limit: 10 of main text + 1 of references)"
[ "$overfull" -gt 0 ] && echo "  $overfull line(s) running into the margin: grep -A3 '^Overfull' $log"
[ "$undef" -gt 0 ] && echo "  $undef undefined reference(s) or citation(s): grep 'undefined' $log"
exit 0
