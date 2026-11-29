"""Command-line interface for pdftomd."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pdftomd.artefacts import (
    discard_new_artefacts_on_error,
    publish_output,
    use_artefact_journal,
)
from pdftomd.core import extract_text_from_pdf
from pdftomd.markers import (
    EMPTY_OCR_MARKER,
    LOW_CONFIDENCE_MARKER_PREFIX,
    has_marker_line,
    strip_extraction_summary,
)
from pdftomd.metadata import get_pdf_metadata
from pdftomd.ocr import OCR_DPI
from pdftomd.rendering import (
    list_page_images,
    render_page_images,
    write_contact_sheets,
)
from pdftomd.stderr_warnings import cli_diagnostics_to_stderr, utf8_lf_stream
from pdftomd.table_format import write_extracted_tables
from pdftomd.tables import extract_tables_from_pdf, extract_text_and_tables
from pdftomd.types import ExtractionOptions, require_positive_int_dpi


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse and return command-line arguments for the PDF extraction CLI.

    Args:
        argv: List of command-line argument strings to parse.

    Returns:
        Parsed command-line arguments as an argparse.Namespace object.
    """
    normalized_argv = ["--help" if arg == "-help" else arg for arg in argv]

    parser = argparse.ArgumentParser(
        prog="pdftomd",
        description="Convert a PDF to Markdown locally: text, headings, and tables, with "
        "inline warnings that mark unreliable content.",
        epilog="""\
Examples:
  # Extract text to stdout:
  pdftomd document.pdf

  # Save text to file without page markers:
  pdftomd document.pdf -o output.txt --plain

  # Process specific page range (embedded text only by default):
  pdftomd document.pdf --pages 1-3,5

  # Enable automatic OCR fallback for missing or corrupted text:
  pdftomd document.pdf --ocr-fallback

  # Force OCR across all selected pages:
  pdftomd document.pdf --force-ocr

  # Force OCR on all selected pages:
  pdftomd document.pdf --pages 1-3 --force-ocr

  # Render full PDF pages as PNG images directly (first-class visual verification mode):
  pdftomd document.pdf --render-pages ./rendered_pages --pages 1-2

  # Extract interleaved Markdown text and images to a directory:
  pdftomd document.pdf --images-output ./images -o output.md

  # Generate image contact sheets from extracted images:
  pdftomd document.pdf --images-output ./images --contact-sheet sheet.png

  # Inspect PDF metadata as JSON:
  pdftomd document.pdf --metadata

  # Extract detected tables to CSV files in a directory:
  pdftomd document.pdf --tables-output ./tables
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("pdf", type=Path, help="Path to the source PDF.")
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        help="Optional output path. Writes to stdout when omitted.",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Do not add page markers and separators.",
    )
    ocr_group = parser.add_mutually_exclusive_group()
    ocr_group.add_argument(
        "--force-ocr",
        "--ocr",
        action="store_true",
        help="Force OCR on all selected pages, ignoring embedded text. Mutually exclusive with --ocr-fallback. "
        "Note: bypasses embedded-path warnings (Type3/unmapped-glyph never fire) -- prefer default extraction when font trust is in question.",
    )
    ocr_group.add_argument(
        "--ocr-fallback",
        action="store_true",
        help="Enable automatic OCR fallback for missing or corrupted text. Opt-in by default. "
        "Mutually exclusive with --force-ocr.",
    )
    ocr_group.add_argument(
        "--no-ocr-fallback",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--no-heuristics",
        action="store_true",
        help="Disable heuristic routing only (corruption ratio, wordless-page OCR). "
        "Deterministic warnings (Type3, unmapped-glyph) still fire. Use when valid "
        "symbol-dense text is falsely flagged as corrupted (e.g. math-heavy PDFs).",
    )
    parser.add_argument(
        "--ocr-engine",
        choices=("tesseract", "rapid"),
        default="tesseract",
        help="OCR backend: tesseract (default, always available) or rapid "
        "(detection-first PP-OCRv6 via RapidOCR+OpenCV; needs rapidocr, "
        "onnxruntime, opencv-python; better on photo pages/sparse captions, "
        "worse on dense equations).",
    )
    parser.add_argument(
        "--pages",
        help="1-indexed pages to process, for example '1-3,7'. Defaults to all pages.",
    )
    parser.add_argument(
        "--metadata",
        action="store_true",
        help="Print local file, PDF metadata, and font-risk assessment as JSON and exit. "
        "The assessment already includes the routing verdict under extraction_assessment.routing.",
    )
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Print only the routing verdict (text_based / needs_ocr / mixed) "
        "with pages_needing_ocr, confidence, and reasons as JSON and exit. "
        "Document-level: --pages is accepted but ignored for routing (warns on stderr). "
        "Combining --metadata --analyze still prints only the verdict.",
    )
    parser.add_argument(
        "--render-pages",
        "--render-page-images",
        type=Path,
        metavar="DIRECTORY",
        help="Render PDF pages as PNG images to DIRECTORY (files named <pdf-stem>_<source-id>_page_NNN.png, page 1-indexed).",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=150,
        metavar="N",
        help="Render resolution in dots per inch for --render-pages output (default: 150). Raise to 300 for dense tables or small text. Must be a positive integer.",
    )
    parser.add_argument(
        "--ocr-dpi",
        type=int,
        default=OCR_DPI,
        metavar="N",
        help="Resolution in dots per inch for OCR page rasterization (default: 300). Must be a positive integer.",
    )
    parser.add_argument(
        "--images-output",
        type=Path,
        metavar="DIRECTORY",
        help="Extract embedded images to DIRECTORY and link as block-level or inline Markdown references "
        "(images smaller than 30 units are discarded). Files are named <pdf-stem>_<source-id>_img_p<page>_b<block>.<ext>, "
        "so different PDFs can share DIRECTORY. REQUIRED for unmapped-glyph fallback renders "
        "(*_unmapped_fallback.png); OCR fallback renders (*_ocr_fallback.png) are written "
        "here when set, else beside the -o output file. With neither destination, no fallback image is written.",
    )
    parser.add_argument(
        "--list-images",
        action="store_true",
        help="Preview embedded image blocks as JSON (page_number, block_no, bbox, width, height, "
        "kept, predicted_stem) and exit; honors --pages. kept:false blocks are <30-unit icons "
        "discarded at extraction -- nothing to fetch. Use before --images-output to pick pages.",
    )
    parser.add_argument(
        "--tables-output",
        type=Path,
        metavar="DIRECTORY",
        help="Extract detected tables to DIRECTORY as collision-safe CSV files; combine with -o to also write extracted text.",
    )
    parser.add_argument(
        "--contact-sheet",
        type=Path,
        metavar="PATH",
        help="Path to output image contact sheet PNG. Requires --images-output; skipped with a stderr warning without it.",
    )
    parser.add_argument(
        "--contact-sheet-cols",
        type=int,
        default=6,
        metavar="N",
        help="Columns per contact sheet (default 6).",
    )
    parser.add_argument(
        "--contact-sheet-max",
        type=int,
        default=48,
        metavar="N",
        help="Max images per contact sheet (default 48).",
    )
    parser.add_argument(
        "--workers",
        "-w",
        type=int,
        default=None,
        metavar="N",
        help="Worker processes (default: auto min(cpu_count, pages, 8) capped by available RAM "
        "at ~500 MiB/worker. Explicit values are honored as-is. Pass --workers 1 if OCR times out under load.",
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Bypass heading-tier clustering and paragraph reflow for faster embedded "
        "extraction. Produces reading-order text without heading Markdown tokens or "
        "paragraph merging. Warnings, tables, image assets, and "
        "page order are preserved. OCR fallback routing is computed on the "
        "fast-formatted text and may differ from default-mode routing. "
        "Default off: use when formatting fidelity is not needed.",
    )
    parser.add_argument(
        "--include-summary",
        action="store_true",
        help="Add the <!-- extraction-summary: ... --> comment as line 1 of the "
        "Markdown. Off by default. The stderr 'extraction-summary: ...' line "
        "when pages carry warnings is emitted either way.",
    )
    return parser.parse_args(normalized_argv)


def _write_tables(
    tables: list[tuple[int, int, list[list[str | None]]]],
    directory: Path,
    pdf_path: Path,
) -> None:
    """Write the tables as CSV files into ``directory`` and list the paths."""
    table_paths = write_extracted_tables(tables, directory, pdf_path=pdf_path)
    if table_paths:
        for table_path in table_paths:
            print(f"Wrote {table_path}")
    else:
        print("No tables found.")


def main(argv: list[str] | None = None) -> int:
    """Entry point: parse arguments and dispatch to the appropriate extraction workflow.

    Standard output, standard error and ``-o`` files are UTF-8 with LF line
    endings on every platform. Argument rejections (and ``--help``) are
    returned as the status ``argparse`` would exit with, never raised.

    Args:
        argv: Command-line arguments to parse. If None, defaults to sys.argv[1:].

    Returns:
        Exit status code (0 for success, non-zero integer on failure).
    """
    # PyMuPDF can bind its default message stream at import time.
    with (
        cli_diagnostics_to_stderr(),
        utf8_lf_stream("stdout"),
        use_artefact_journal(None),
    ):
        return _run(argv if argv is not None else sys.argv[1:])


def _run(argv: list[str]) -> int:
    """Parse ``argv`` and run the requested workflow; see :func:`main`."""
    try:
        args = parse_args(argv)
    except SystemExit as exit_request:
        code = exit_request.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print(code, file=sys.stderr)
        return 1
    pdf_path = args.pdf.expanduser()

    if not pdf_path.exists():
        print(f"PDF not found: {pdf_path}", file=sys.stderr)
        return 1
    if not pdf_path.is_file():
        print(f"PDF path is not a file: {pdf_path}", file=sys.stderr)
        return 1

    try:
        for option, dpi in (("--dpi", args.dpi), ("--ocr-dpi", args.ocr_dpi)):
            require_positive_int_dpi(dpi, option)
        output_file = args.output.expanduser() if args.output else None
        if output_file is not None:
            same_source = output_file.resolve() == pdf_path.resolve()
            if not same_source:
                try:
                    same_source = output_file.samefile(pdf_path)
                except FileNotFoundError:
                    pass
            if same_source:
                print("Output path must not refer to the source PDF.", file=sys.stderr)
                return 1
        if args.metadata and not args.analyze:
            print(json.dumps(get_pdf_metadata(pdf_path), indent=2, sort_keys=True))
            return 0
        if args.analyze:
            if args.pages:
                print(
                    "Warning: --analyze assesses the whole document; --pages is ignored for routing. "
                    "Filter pages_needing_ocr against your --pages selection yourself.",
                    file=sys.stderr,
                )
            assessment = get_pdf_metadata(pdf_path)["extraction_assessment"]
            if assessment is None:
                print(
                    f"PDF is password-protected: {pdf_path}. Routing needs the "
                    "decrypted file; decrypt it first (--metadata reports "
                    "is_encrypted and needs_password).",
                    file=sys.stderr,
                )
                return 1
            print(json.dumps(assessment["routing"], indent=2, sort_keys=True))
            return 0
        if args.list_images:
            print(json.dumps(list_page_images(pdf_path, pages=args.pages), indent=2))
            return 0

        if args.render_pages:
            rendered_paths = render_page_images(
                pdf_path,
                args.render_pages.expanduser(),
                pages=args.pages,
                dpi=args.dpi,
            )
            if rendered_paths:
                for img_path in rendered_paths:
                    print(f"Wrote {img_path}")
            else:
                print("No pages rendered.")
            return 0

        return _extract_and_write(args, pdf_path, output_file)
    except Exception as exc:
        print(f"Error extracting PDF text: {exc}", file=sys.stderr)
        return 1


def _extract_and_write(
    args: argparse.Namespace, pdf_path: Path, output_file: Path | None
) -> int:
    """Extract Markdown and tables, write the requested outputs and return the status.

    If this raises, nothing the run created is left behind: not the images, OCR
    page images, tables directory or ``-o`` file it wrote. The Markdown is built
    in full before ``output_file`` is touched, so a failing run never truncates
    an existing one.
    """
    images_output = args.images_output.expanduser() if args.images_output else None
    tables_output = args.tables_output.expanduser() if args.tables_output else None
    with discard_new_artefacts_on_error(
        independent=True,
        images_output=images_output,
        output_file=output_file,
        tables_output=tables_output,
        contact_sheet=(args.contact_sheet.expanduser() if args.contact_sheet else None),
    ):
        if tables_output is not None and not args.output:
            # Tables only: no Markdown is produced, so analyze the pages once here.
            _write_tables(
                extract_tables_from_pdf(pdf_path, pages=args.pages),
                tables_output,
                pdf_path,
            )
            return 0
        workers = getattr(args, "workers", None)

        options = ExtractionOptions(
            page_breaks=not args.plain,
            ocr_fallback=bool(args.ocr_fallback and not args.no_ocr_fallback),
            force_ocr=args.force_ocr,
            no_heuristics=args.no_heuristics,
            pages=args.pages,
            images_output=images_output,
            output_file=output_file,
            workers=workers,
            ocr_dpi=args.ocr_dpi,
            ocr_engine=args.ocr_engine,
            fast=args.fast,
            # The stderr mirror reads line 1, so always request it here and
            # drop it from the written Markdown unless --include-summary.
            include_summary=True,
        )
        if tables_output is not None:
            # Markdown and tables together: one page analysis feeds both (INV-23).
            text, tables = extract_text_and_tables(pdf_path, options)
            _write_tables(tables, tables_output, pdf_path)
        else:
            text = extract_text_from_pdf(pdf_path, options=options)

        summary_line = text.partition("\n")[0]
        if "pages_with_warnings=[]" not in summary_line:
            print(
                summary_line.removeprefix("<!-- ").removesuffix(" -->"),
                file=sys.stderr,
            )

        if has_marker_line(text, LOW_CONFIDENCE_MARKER_PREFIX) or has_marker_line(
            text, EMPTY_OCR_MARKER
        ):
            print(
                "Warning: Low confidence or empty OCR result detected on one or more pages. "
                "Visually verify rendered fallback images before relying on numeric/tabular data.",
                file=sys.stderr,
            )

        if has_marker_line(text, "<!-- extraction-warning:"):
            print(
                "Warning: Extraction warnings detected on one or more pages. "
                "Visually verify rendered page images (--render-pages) before relying on extracted text or equations. "
                "Rendering requires a vision-capable reader: text-only agents should treat this content as unverified and escalate.",
                file=sys.stderr,
            )

        if not args.include_summary:
            text = strip_extraction_summary(text)

        sheet_paths: list[Path] = []
        if args.contact_sheet and not images_output:
            print(
                "Warning: --contact-sheet requires --images-output; skipping contact sheet.",
                file=sys.stderr,
            )
        if args.contact_sheet and images_output:
            sheet_paths = write_contact_sheets(
                images_output,
                args.contact_sheet.expanduser(),
                cols=args.contact_sheet_cols,
                max_per_sheet=args.contact_sheet_max,
                pdf_path=pdf_path,
            )

        if output_file is not None:
            with publish_output(
                output_file, follow_symlinks=True, preserve_mode=True
            ) as temporary:
                temporary.write_text(text, encoding="utf-8", newline="\n")
            print(f"Wrote {output_file}")
        else:
            print(text, end="")

        if args.contact_sheet and images_output:
            if sheet_paths:
                for sheet_path in sheet_paths:
                    print(f"Wrote {sheet_path}")
            else:
                print("No images found for contact sheet.")

        return 0


if __name__ == "__main__":
    raise SystemExit(main())
