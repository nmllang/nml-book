# nml-book

[简体中文](README.zh-CN.md) | English

Standalone repository for the complete NML teaching book (A15), organized as a Quarto Book: a single source produces both the web book and the print PDF. This repository contains only the finished book; the programming guide, migration guide, specification documents, and benchmark suite are maintained separately.

## Directory layout

- `source/`: Quarto Book chapter sources. Four parts each in `part-N/`, with an `index.qmd` part introduction and 21 `chapter-NN.qmd` files; `appendix/` contains Appendices A–F, exercises, and references.
- `_quarto.yml`: book configuration, defining chapter order, HTML/PDF formats, bibliography, and download items.
- `scripts/build_book.py`: rebuilds the entire book in one pass from the read-only A15 source (clean → trim → semantic references → split into chapters → generate `_quarto.yml`).
- `scripts/rules/`: cleaning, trimming, and reference conversion rules used by the rebuild script.
- `scripts/qa_math.py`: static QA checking math delimiters, reference targets, label uniqueness, fenced block pairing, and chapter structure.
- `refs-map.csv`, `link-debt.md`: mapping from legacy numbers to semantic labels, and the list of unresolved references.
- `references.bib`: BibTeX entries for the further-reading list at the end of the book.
- `.github/workflows/book.yml`: CI and release gates.

## Rebuilding from source

By default, the rebuild script reads the read-only source from a sibling repository; the source itself is not in this repository and is never modified by the script:

```bash
python scripts/build_book.py
python scripts/build_book.py --source /path/to/A15.md --root /path/to/nml-book
```

Rebuilds are deterministic: the same source and rules produce identical files. To run QA on the existing source without rebuilding:

```bash
python scripts/qa_math.py source
```

## Rendering

Local rendering requires Quarto, Pandoc, and XeLaTeX (including the `fonts-noto-cjk` CJK font):

```bash
quarto render --to html
quarto render --to pdf
```

HTML output is written to `_book/`, which is listed in `.gitignore`. CI handles render verification, so installing the toolchain locally is not required. `keep-tex: true` in the PDF output retains the LaTeX source for further typesetting work.

## CI and releases

`book.yml` runs static QA and HTML rendering on pull requests and pushes to `main`, without publishing. No online preview is provided during review: the Pages deployment step and `deploy` job are gated by the repository variable `PAGES_ENABLED`; unless it is set to `true`, the workflow only validates.

Print editions are produced only on `book-v*` tags: the PDF and LaTeX source are uploaded to a GitHub Release and frozen as a `print/vX.Y/` snapshot. Once a `book-v*` tag is published, its snapshot no longer accepts content changes; errata go into `errata.md` and the next edition.

## License

Copyright (c) 2026 NewtonRank (理秩科技).

- Documentation, specification text, and examples in this repository are licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/); see [LICENSE](LICENSE). Sharing and adaptation, including commercial use, are permitted with attribution.
- Tooling and scripts under `scripts/` are licensed under [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0); see [LICENSE-CODE](LICENSE-CODE) and [scripts/NOTICE](scripts/NOTICE).
- Third-party assets retain their respective licenses.
