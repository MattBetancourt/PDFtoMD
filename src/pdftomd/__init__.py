"""pdftomd - A versatile PDF text extraction library and CLI tool."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pdftomd._version import __version__ as __version__

if TYPE_CHECKING:
    from pdftomd.cli import main, parse_args
    from pdftomd.core import (
        extract_text_from_pdf,
        extract_text_from_pdf as extract_pdf_text,
    )
    from pdftomd.embedded import (
        extract_embedded_pages,
        extract_embedded_text,
    )
    from pdftomd.markers import (
        format_extraction_summary,
        summarize_page_warnings,
    )
    from pdftomd.metadata import (
        classify_pdf,
        get_pdf_metadata,
    )
    from pdftomd.ocr import (
        extract_ocr_pages,
        extract_ocr_text,
        extract_rapid_pages,
    )
    from pdftomd.rendering import (
        extract_page_images,
        list_page_images,
        render_page_images,
        write_contact_sheets,
    )
    from pdftomd.table_format import (
        sanitize_cell,
        to_markdown_table,
        write_extracted_tables,
    )
    from pdftomd.tables import (
        DetectedTable,
        extract_tables_from_pdf,
        extract_tables_with_bboxes,
    )
    from pdftomd.tesseract import probe_ocr_backend
    from pdftomd.types import (
        ExtractionOptions,
        PageResult,
    )

# Lazily re-exported public API so agents can rely on the obvious import:
#     from pdftomd import extract_text_from_pdf, get_pdf_metadata, ...
# Lazy (PEP 562) rather than eager to avoid circular imports — the
# submodules import each other, never this package's attributes.
_LAZY_EXPORTS: dict[str, str] = {
    # Public types & core orchestration
    "ExtractionOptions": "pdftomd.types",
    "PageResult": "pdftomd.types",
    "DetectedTable": "pdftomd.tables",
    "TableProvenance": "pdftomd.tables",
    "extract_text_from_pdf": "pdftomd.core",
    "extract_pdf_text": "pdftomd.core",
    # CLI
    "main": "pdftomd.cli",
    "parse_args": "pdftomd.cli",
    # Metadata & preflight classification
    "classify_pdf": "pdftomd.metadata",
    "get_pdf_metadata": "pdftomd.metadata",
    # Embedded extraction & font statistics
    "extract_embedded_pages": "pdftomd.embedded",
    "extract_embedded_text": "pdftomd.embedded",
    "cluster_heading_tiers": "pdftomd.fontstats",
    "discover_base_font_size": "pdftomd.fontstats",
    "extract_document_font_stats": "pdftomd.fontstats",
    # OCR & Tesseract backend
    "OCR_DPI": "pdftomd.ocr",
    "OCR_PROVENANCE": "pdftomd.ocr",
    "extract_ocr_pages": "pdftomd.ocr",
    "extract_ocr_text": "pdftomd.ocr",
    "extract_rapid_pages": "pdftomd.ocr",
    "probe_ocr_backend": "pdftomd.tesseract",
    # Rendering & image extraction
    "render_page_images": "pdftomd.rendering",
    "extract_page_images": "pdftomd.rendering",
    "list_page_images": "pdftomd.rendering",
    "write_contact_sheets": "pdftomd.rendering",
    # Tables, formatting, and geometry
    "extract_tables_from_pdf": "pdftomd.tables",
    "extract_tables_with_bboxes": "pdftomd.tables",
    "to_markdown_table": "pdftomd.table_format",
    "write_extracted_tables": "pdftomd.table_format",
    "sanitize_cell": "pdftomd.table_format",
    "table_quality_issues": "pdftomd.table_format",
    "intersection_area": "pdftomd.geometry",
    # Markers & diagnostics
    "TYPE3_FONT_WARNING": "pdftomd.markers",
    "OCR_BACKEND_UNAVAILABLE_WARNING": "pdftomd.markers",
    "OCR_TIMEOUT_WARNING": "pdftomd.markers",
    "CHART_GRID_TABLE_WARNING": "pdftomd.markers",
    "format_extraction_summary": "pdftomd.markers",
    "summarize_page_warnings": "pdftomd.markers",
}

__all__ = [
    "ExtractionOptions",
    "PageResult",
    "DetectedTable",
    "extract_text_from_pdf",
    "extract_pdf_text",
    "classify_pdf",
    "get_pdf_metadata",
    "extract_embedded_pages",
    "extract_embedded_text",
    "extract_ocr_pages",
    "extract_ocr_text",
    "extract_rapid_pages",
    "probe_ocr_backend",
    "render_page_images",
    "extract_page_images",
    "list_page_images",
    "write_contact_sheets",
    "extract_tables_from_pdf",
    "extract_tables_with_bboxes",
    "to_markdown_table",
    "write_extracted_tables",
    "sanitize_cell",
    "format_extraction_summary",
    "summarize_page_warnings",
    "main",
    "parse_args",
    "__version__",
]


def __getattr__(name: str) -> Any:
    """Resolve public API names from their defining submodules on first use.

    Raises:
        AttributeError: If name is not a recognized lazy export.
    """
    module_name = _LAZY_EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    target_attr = "extract_text_from_pdf" if name == "extract_pdf_text" else name
    return getattr(importlib.import_module(module_name), target_attr)
