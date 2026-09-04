#!/bin/bash
# Rebuild the PDFs from the markdown sources.  Usage: ./build.sh
set -e
SRC=..

render () {
  python3 prep.py "$1" _tmp.md
  pandoc _tmp.md -o "$2" \
    --pdf-engine=xelatex --toc --toc-depth=2 --highlight-style=tango \
    -V geometry:margin=0.9in -V fontsize=10pt \
    -V mainfont="DejaVu Serif" -V sansfont="DejaVu Sans" \
    -V monofont="DejaVu Sans Mono" -V monofontoptions="Scale=0.78" \
    -V mainfontoptions="Scale=0.92" \
    -V colorlinks=true -V linkcolor=black -V toccolor=black \
    -V title="$3" -V subtitle="$4" \
    -H head.tex
  rm -f _tmp.md
}

render $SRC/WALKTHROUGH.md walkthrough.pdf \
  "Building a systolic array from nothing" \
  "2x2 output-stationary bring-up for the 8x8 BF16 array"

render $SRC/DESIGN.md design-notes.pdf \
  "Design notes" \
  "2x2 output-stationary systolic array"

render $SRC/LEARNING-PATH.md learning-path.pdf \
  "Learning path" \
  "From this repo to the 8x8 BF16 tapeout"
