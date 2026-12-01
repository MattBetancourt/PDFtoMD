# Changelog

User-facing changes and release history for PDFtoMD.

## 0.4.0 - 2026-12-01

- Update runtime dependencies: `Pillow` (`12.2.0` -> `13.0.0`) and `pypdf`
  (`6.12.1` -> `6.21.4`).
- Install the PDFtoMD skill in coding agents for local PDF extraction.
- Process multiple PDFs and directories, including recursive directory trees,
  with per-document reports or aggregate JSON output.
- Use `--fail-on-warning`, `--quiet`, and `--version` for scripted workflows.
  Batch processing continues after a document fails and reports failures through
  its exit status.
- Check OCR backend availability with `--check-ocr`, configure the Tesseract
  timeout, and control result caching with `--cache-dir` or `--no-cache`.

## 0.3.51 - 2026-11-29

First public release for Python 3.12 and later. PDFtoMD processes files locally
and is distributed as a wheel and source archive through GitHub Releases.

- Extract text, headings, and reading order as Markdown. Export detected tables
  as Markdown or CSV.
- Preserve external HTTP and HTTPS links. Export embedded images and render
  dense vector figures to PNG with `--images-output`.
- Use optional Tesseract or RapidOCR and opt in to caching for repeated runs.

See the [v0.3.51 release](https://github.com/MattBetancourt/PDFtoMD/releases/tag/v0.3.51)
for the original benchmark evidence and known extraction limitations.
