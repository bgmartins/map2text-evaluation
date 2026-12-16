An Auditable LLM Judge for Map Descriptions

The main file is icc-abstract.tex. It uses the Abstracts of the ICA class,
bibliography style and logo from the conference template.
https://www.ica-conference-publications.net/ica-abstracts_latex_template.zip

Build from this directory with pdfLaTeX and BibTeX.

    pdflatex icc-abstract.tex
    bibtex icc-abstract
    pdflatex icc-abstract.tex
    pdflatex icc-abstract.tex

The source looks for walk.png beside the manuscript or in ../examples/.
For Overleaf, upload the contents of this directory and copy the original
../examples/walk.png into the project root. Select icc-abstract.tex as the
main document and use pdfLaTeX. The standalone source ZIP already contains
the map. The bibliography source is refs.bib. The compiled bibliography
is icc-abstract.bbl.

Table 1 reproduces W11 through W15 in examples/cases.jsonl. Figure 1 uses
the same walking map that the judge sees.
