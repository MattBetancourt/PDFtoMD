# PDFtoMD

A local Python library and CLI for converting PDFs to Markdown. It reconstructs
reading order, headings and tables from embedded PDF content, preserves native
HTTP(S) links, exports raster images and dense vector figures, and reports
unreliable content with warning comments. Optional OCR runs locally with
Tesseract or RapidOCR.

This is the release-candidate port for version 0.3.51, prepared for review. It
has not been released. No benchmark score is claimed here: pinned reproduction
references belong to the separate benchmark publication work.

## Install

Requires Python 3.12 or newer. Download the wheel from the selected GitHub Release
when a release is available, then install the downloaded file:

```sh
pip install ./pdftomd-0.3.51-py3-none-any.whl
```

Until then, use the wheel built from this repository's source distribution.
PyPI installation is not the distribution route. Optional Tesseract support can
be installed from the same wheel with an extra:

```sh
pip install "./pdftomd-0.3.51-py3-none-any.whl[ocr-tesseract]"
```

The Tesseract extra also needs the Tesseract executable on PATH, or its full
path in `TESSERACT_CMD`. The `ocr-rapid` extra installs RapidOCR and its runtime.

## Use

```sh
pdftomd report.pdf
pdftomd report.pdf -o report.md
python -m pdftomd --help
pdftomd report.pdf --workers 2
pdftomd report.pdf --images-output ./images -o report.md
```

```python
from pathlib import Path
from pdftomd import extract_text_from_pdf

markdown = extract_text_from_pdf(Path("report.pdf"))
print(markdown)
```

Caching is opt-in through `cache_dir` or `PDFTOMD_CACHE_DIR`. Public cache files
use the `pdftomd-` namespace. No private-package aliases are provided.

## Limitations

- Scanned PDFs need OCR (`--ocr-fallback` or `--force-ocr`). OCR works on whole
  pages and loses native table and body structure on those pages.
- Tables are strongest on ruled and shaded grids. Borderless tables, tight
  sub-gutter spacing, filled callouts or parallel prose read as grids, and
  contents and index pages remain known gaps. Check tables against the rendered
  page when cell values matter.
- Charts are not reconstructed. Dense vector figures are exported as rendered
  images only when `--images-output` is given.
- Native HTTP(S) link annotations become Markdown links; internal navigation and
  other schemes keep readable labels without destinations.
- Password-protected PDFs must be decrypted first.
- Headings and reading order remain heuristic.

This packaging smoke does not establish corpus quality or release acceptance.

## Validation in this repository

The source tree contains `scripts/smoke_installed.py`, a build/install workflow
for Ubuntu and Windows with Python 3.12, and a tag-triggered release workflow
that verifies the tag, builds the source archive and wheel, smoke-tests the
installed wheel and attaches the files with `SHA256SUMS` to a draft GitHub
Release. It never publishes. These are packaging checks; they do not replace the
development suite, frozen controls or full-corpus evidence. The sdist contains
production Python files, this README, packaging metadata and license notices
only. It also retains `hatch_build.py`, a packaging helper that removes implicit
VCS ignore files from the archive's explicit allowlist.

## License

AGPL-3.0-or-later. See [LICENSE](LICENSE) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), which also lists the licenses
of the runtime dependency closure. PyMuPDF is used under its AGPL license. Both
license files are also installed in the wheel metadata's licenses directory. No
corpus PDFs, test fonts or private development records ship.
