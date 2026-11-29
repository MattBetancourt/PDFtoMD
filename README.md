# PDFtoMD

Local-first Python library and CLI for converting PDFs into layout-aware Markdown.

[![GitHub Release](https://img.shields.io/github/v/release/MattBetancourt/PDFtoMD?style=flat-square&color=334155)](https://github.com/MattBetancourt/PDFtoMD/releases)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-1e293b?style=flat-square&logo=python&logoColor=cbd5e1)](https://www.python.org/downloads/)
[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-475569?style=flat-square)](LICENSE)
[![Packaging CI](https://img.shields.io/github/actions/workflow/status/MattBetancourt/PDFtoMD/ci.yml?style=flat-square&label=packaging%20ci)](https://github.com/MattBetancourt/PDFtoMD/actions/workflows/ci.yml)

[Overview](#overview) · [Capabilities](#capabilities) · [Install](#install) · [Usage](#usage) · [Benchmarks](#benchmarks-and-trade-offs) · [Limitations](#limitations) · [License](#license)

## Overview

PDFtoMD converts PDFs into structured Markdown on local CPU without external API calls, GPUs, or neural layout models. Designed for RAG ingestion and privacy-sensitive document pipelines, it reconstructs reading order, headings, lists, and tables directly from embedded PDF geometry via PyMuPDF. On the 200-document OpenDataLoader benchmark, PDFtoMD 0.3.51 scores 0.902 overall, leading evaluated peers on text sequence and heading-grouping fidelity without ML layout models while trailing Docling on complex borderless tables.

When a document contains Type3 fonts, unmapped glyphs, or image-only pages, PDFtoMD surfaces inline HTML warning comments in the Markdown output (and diagnostics on `stderr` in the CLI) instead of silently dropping or guessing text. Optional whole-page OCR runs locally with Tesseract or RapidOCR.

## Capabilities

- **Embedded-text layout and reading order:** Reconstructs multi-column reading flow, paragraphs, lists, and font-tier headings from native PDF geometry.
- **Table extraction:** Converts ruled, shaded, and structured grids into Markdown tables inline, or exports detected tables as collision-safe CSV files (`--tables-output`).
- **Native HTTP(S) link preservation:** Preserves external HTTP(S) link annotations as Markdown `[label](url)` links.
- **Raster and dense vector figure export:** With `--images-output`, exports embedded raster images (discarding icons smaller than 30 units) and renders clustered dense vector figures as cropped PNGs, while bounding vector-path inspection so complex drawings do not stall text extraction; optionally generates image contact sheets (`--contact-sheet`).
- **Full-page PNG rendering:** Renders selected pages as standalone PNGs via `--render-pages` and `--dpi` for visual verification without emitting Markdown.
- **Optional local OCR:** Supports opt-in fallback OCR (`--ocr-fallback`) for missing or corrupted text and forced whole-page OCR (`--force-ocr`) via local Tesseract (default) or RapidOCR (`--ocr-engine rapid`).
- **Preflight inspection and reliability warnings:** Emits `<!-- extraction-warning: ... -->` comments (and an optional `--include-summary` header) for unreliable text, alongside JSON metadata and routing preflight (`--metadata`, `--analyze`).
- **Opt-in caching and multiprocessing:** Supports bounded on-disk result caching (`cache_dir` or `PDFTOMD_CACHE_DIR`) and RAM-bounded parallel page processing (`--workers`).

## Install

Requires Python 3.12 or newer. `PDFtoMD` is distributed through GitHub Releases (not PyPI). Download the wheel from the target release and install it locally:

```sh
pip install ./pdftomd-0.3.51-py3-none-any.whl
```

To install from a local source checkout instead of a release wheel, run `pip install .` (or `pip install ".[ocr-tesseract]"`).

Optional local OCR engines install as wheel extras:

```sh
# Tesseract backend (requires the tesseract binary on PATH or TESSERACT_CMD set)
pip install "./pdftomd-0.3.51-py3-none-any.whl[ocr-tesseract]"

# RapidOCR backend (installs rapidocr, onnxruntime, and opencv-python)
pip install "./pdftomd-0.3.51-py3-none-any.whl[ocr-rapid]"
```

## Usage

### CLI

```sh
# Extract Markdown to stdout
pdftomd report.pdf

# Write Markdown to a file
pdftomd report.pdf -o report.md

# Select specific pages and set worker processes
pdftomd report.pdf --pages 1-5 --workers 2 -o report.md

# Export embedded raster images and dense vector figures alongside Markdown
pdftomd report.pdf --images-output ./images -o report.md

# Enable local OCR fallback for missing or corrupted text
pdftomd report.pdf --ocr-fallback -o report.md

# Export detected tables to CSV files
pdftomd report.pdf --tables-output ./tables

# Inspect document routing verdict as JSON before extracting
pdftomd report.pdf --analyze

# List all CLI flags and options (python -m pdftomd --help works identically)
pdftomd --help
```

### Python API

```python
from pathlib import Path
from pdftomd import ExtractionOptions, extract_text_from_pdf

markdown = extract_text_from_pdf(Path("report.pdf"))
print(markdown)

# Pass ExtractionOptions (or keyword arguments) for OCR or worker settings
options = ExtractionOptions(ocr_fallback=True, workers=2)
markdown_with_ocr = extract_text_from_pdf(Path("report.pdf"), options=options)
```

### Caching

Result caching is opt-in and disabled by default (`None`). Enable it per call by passing `cache_dir` to `extract_text_from_pdf`, or process-wide through `PDFTOMD_CACHE_DIR`:

```sh
export PDFTOMD_CACHE_DIR=./.cache/pdftomd
```

Cache files use the `pdftomd-` prefix (bounded to 128 entries) and key on document bytes, selected pages, extraction options, and backend versions. Requests that write side-effect files (`images_output` or `output_file`), trigger OCR fallback, or encounter OCR timeouts, low-confidence/empty OCR results, unavailable OCR backends, or page extraction/table failures bypass the cache.

## Benchmarks and trade-offs

Quality was evaluated on the full 200-document [OpenDataLoader benchmark](https://github.com/opendataloader-project/opendataloader-bench) corpus (`opendataloader-bench` commit `7af1d8f4d0c09f51ea1a5c6ba5f66e993286d109`, evaluator digest `99c22bd79c2fe4ada21c86c57f4ddc174a8c862f59a41f7d6635d31ce7a22942`). Full-corpus rows cover the same 200 PDFs with zero missing predictions: 200 documents for NID and NID-S, 42 reference-table documents for TEDS and TEDS-S, and 107 documents for MHS and MHS-S.

PDFtoMD 0.3.51 ran with `ocr_fallback=False`, `cache_dir=None`, `page_breaks=False`, and `workers=1` on PyMuPDF 2.2. Peer rows use pinned releases from a frozen peer comparison under their recorded extraction settings (including model and OCR differences where enabled), so the table compares as-run output quality instead of isolating a single mechanism. Speed and memory are measured separately and are not ranked here.

| Extractor | Overall | NID | NID-S | TEDS | TEDS-S | MHS | MHS-S |
|---|---:|---:|---:|---:|---:|---:|---:|
| **PDFtoMD 0.3.51** | **0.902** | **0.926** | **0.928** | 0.845 | 0.861 | **0.850** | **0.913** |
| Docling 2.141.0 | 0.891 | 0.905 | 0.856 | **0.925** | **0.944** | 0.830 | 0.905 |
| Liteparse 2.16.0 | 0.886 | 0.917 | 0.922 | 0.818 | 0.844 | 0.821 | 0.891 |
| OpenDataLoader hybrid 2.5.14 | 0.877 | 0.915 | 0.904 | 0.676 | 0.911 | 0.822 | 0.888 |
| pdf-inspector 1.25.2 | 0.870 | 0.911 | 0.901 | 0.800 | 0.842 | 0.777 | 0.859 |
| OpenDataLoader plain 2.5.14 | 0.842 | 0.912 | 0.916 | 0.483 | 0.506 | 0.757 | 0.837 |

- **Metrics (0 to 1, higher is better):** **Overall** is the per-document mean of available NID, TEDS, and MHS scores averaged across all 200 documents (not the mean of the three column means). **NID** measures normalized text sequence similarity across the full Markdown output; **NID-S** measures the same text comparison after removing tables. **TEDS** measures table structure and cell text similarity; **TEDS-S** measures table structure without cell text. **MHS** measures heading and content grouping similarity, and **MHS-S** measures that grouping structure without text; the evaluator treats all heading levels (`#`, `##`, etc.) as equivalent.
- **Partial and separate peer runs (not ranked above):** **Marker 2.0.0** was evaluated only on a 68-document hard subset (42 TEDS, 36 MHS) and cannot be ranked against full-corpus rows. **PyMuPDF4LLM 2.1** was evaluated separately in a pairwise 200-document comparison against an earlier baseline on the same corpus and evaluator and was not rerun on 0.3.51.
- **Peer settings:** Docling (`DocumentConverter().export_to_markdown()`, native text plus conditional OCR) and OpenDataLoader hybrid (`hybrid='docling-fast'` with Docling 2.141.0 CPU backend, 97/200 routed) ran on CPU with layout and table models. Liteparse (`ocr` off, `extract_links` false), pdf-inspector, and OpenDataLoader plain (`table_method='cluster'`) ran rule-based extraction without models.

### Where PDFtoMD works well

- **Embedded-text layout and reading order:** PDFtoMD reconstructs columns, reading flow, and sections from PyMuPDF geometry without neural layout models, leading all full-corpus peers on **NID (0.926)**, **NID-S (0.928)**, **MHS (0.850)**, **MHS-S (0.913)**, and **Overall (0.902)**.
- **Native HTTP(S) link preservation:** External HTTP(S) annotations are kept as Markdown `[label](url)` links. Because the benchmark evaluator does not score link targets and counts added Markdown link syntax as text difference, link preservation carries a small measured NID cost relative to plain text, which is accepted for link fidelity.

### Where peers lead and known trade-offs

- **Table structure on borderless or complex grids:** **Docling 2.141.0** leads on **TEDS (0.925 vs. 0.845)** and **TEDS-S (0.944 vs. 0.861)**, and **OpenDataLoader hybrid 2.5.14** leads PDFtoMD on **TEDS-S (0.911 vs. 0.861)** (while scoring `0.676` on TEDS due to cell-text and routing losses in that pinned release). Neural table-structure models outperform rule-based grid detection on borderless, multi-span, and tight-gutter layouts.
- **Whole-page OCR vs. vision/OCR-first pipelines:** Region-level OCR and layout models retain table and section structure on scanned inputs, whereas PDFtoMD treats OCR as a whole-page text fallback.
- **Heuristic headings vs. semantic classifiers:** Font, size, and layout heuristics trail semantic classifiers on subtle visual cues (small-caps headings, raised numeric markers, or unstyled body-font headings), and MHS scores reflect content grouping without validating heading-level hierarchy.

A separate benchmark reproduction repository with pinned dependencies and evaluation scripts (without redistributing third-party corpus PDFs) is planned after the first release.

## Limitations

- **Scanned PDFs and OCR structure:** Scanned or image-only pages require `--ocr-fallback` or `--force-ocr`. OCR operates on whole pages and loses native table and body structure on those pages.
- **Table detection gaps:** Table extraction is strongest on ruled and shaded grids. Borderless tables, tight sub-gutter spacing, filled callouts or parallel prose misread as grids, and contents or index pages remain known gaps. Verify extracted tables against rendered pages (`--render-pages`) when cell accuracy matters.
- **Charts and dense vector drawings:** Charts are not reconstructed into structured data or tables. Dense vector figures are exported as rendered PNGs only when `--images-output` is specified.
- **Non-HTTP(S) links:** Native HTTP(S) link annotations become Markdown links; internal PDF navigation links and other schemes keep readable labels without link targets.
- **Encrypted PDFs:** Password-protected PDFs must be decrypted before extraction (`--metadata` reports `is_encrypted` and `needs_password`).
- **Heuristic headings and reading order:** Headings and reading order remain heuristic.

## License

`AGPL-3.0-or-later`. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). `PyMuPDF` is used under its GNU AGPL-3.0 license rather than an Artifex commercial license, so `PDFtoMD` retains `AGPL-3.0-or-later` copyleft obligations for distribution and network-service use (Section 13). [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) documents adapted upstream mechanisms (`liteparse`, `pdf-inspector`, and `Docling`) and the licenses of the runtime dependency closure. Both license files are installed in the wheel metadata's `licenses` directory.
