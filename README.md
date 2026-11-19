# PDFtoMD

A local Python library and CLI for converting PDFs to Markdown. It reconstructs
reading order, headings and tables from embedded PDF content, preserves native
HTTP(S) links, exports raster images and reports unreliable content with warning
comments. Optional OCR runs locally with Tesseract or RapidOCR.

This is a local public-readiness proposal for version 0.3.31. A public repository
and release have not been created. No benchmark score is claimed here: pinned
reproduction references belong to the separate benchmark publication work.

## Install

Requires Python 3.12 or newer. Download the wheel from the selected GitHub Release
when a release is available, then install the downloaded file:

```sh
pip install ./pdftomd-0.3.31-py3-none-any.whl
```

For this local proposal, use the wheel built from its source distribution.
PyPI installation is not the distribution route. Optional Tesseract support can
be installed from the same wheel with an extra:

```sh
pip install "./pdftomd-0.3.31-py3-none-any.whl[ocr-tesseract]"
```

The Tesseract extra also needs the Tesseract executable on PATH, or its full
path in `TESSERACT_CMD`. The `ocr-rapid` extra installs RapidOCR and its runtime.

## Use

```sh
pdftomd report.pdf
pdftomd report.pdf -o report.md
python -m pdftomd --help
pdftomd report.pdf --workers 2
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

This packaging smoke does not establish corpus quality or release acceptance.
Vector-drawn figures are not exported as images. OCR uses whole pages and can
lose table structure. Password-protected PDFs must be decrypted first.
Headings and reading order remain heuristic. The optional `psutil` dependency
provides a memory cap on automatic workers; base Windows installs should choose
`--workers` explicitly for large documents. See the candidate release notes for
the complete release limitations when those notes are finalized.

## Local validation

The proposed source tree contains `scripts/smoke_installed.py` and a build/install
workflow for Ubuntu and Windows with Python 3.12. These are packaging checks;
they do not replace the development suite, frozen controls, full-corpus evidence
or the separately authorized release workflow. The sdist contains production
Python files, this README, packaging metadata and license notices only.
The source archive also retains `hatch_build.py`, a packaging helper that removes
implicit VCS ignore files from the archive's explicit allowlist. Private project
documentation, research, reviews, decisions, backlog, handoff and editorial notes
are excluded from the proposed public source tree and both distribution formats.

## License

AGPL-3.0-or-later. See [LICENSE](LICENSE) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). PyMuPDF is used under its AGPL
license. Both license files are also installed in wheel metadata's licenses
directory. No corpus PDFs, AMS test font or private development records ship.
