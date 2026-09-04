# Regenerating the PDFs

The markdown in the repo root is the source of truth; these are just the
rendering scripts.

    cd docs && ./build.sh

Produces `walkthrough.pdf` and `design-notes.pdf` alongside this file.

Requires `pandoc`, `texlive-xetex`, `lmodern`, `texlive-latex-extra`, and the
DejaVu fonts:

    sudo apt install pandoc texlive-xetex texlive-latex-extra lmodern fonts-dejavu

`prep.py` handles the two things that don't survive a straight markdown-to-PDF
conversion: the collapsible answers block, and glyphs missing from DejaVu Serif.
