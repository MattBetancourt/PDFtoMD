"""Extraction markers, warning templates, and verdict formatters.

This module is a zero-dependency leaf holding stable warning comment literals,
format templates, and string-matching predicates for extraction reliability.
No other `pdftomd` modules may be imported here.
"""

from __future__ import annotations

import re

# Static warning and reliability marker constants
TYPE3_FONT_WARNING = "<!-- extraction-warning: Type3 font lacks ToUnicode mapping; local OCR required -->"

UNMAPPED_GLYPH_WARNING = (
    "<!-- extraction-warning: page contains {count} block(s) with unmapped glyphs "
    "(font lacks ToUnicode mapping; renderer shows \ufffd); equations/tables on this "
    "page may be corrupt — visually verify against the rendered page image -->"
)

OCR_TIMEOUT_WARNING = (
    "<!-- extraction-warning: OCR timed out or failed on page {page_number}; "
    "output below is embedded text only — retry with --workers 1 or re-run "
    "when the machine is idle -->"
)

OCR_PAGE_RENDER_FAILED_WARNING = (
    "<!-- extraction-warning: OCR could not load or render page {page_number}; "
    "page content is incomplete; check the PDF and file access before retrying -->"
)

OCR_BACKEND_UNAVAILABLE_WARNING = (
    "<!-- extraction-warning: OCR backend '{engine}' unavailable; "
    "page {page_number} not OCRed, embedded text retained; "
    "install the OCR backend to recover scanned/image content -->"
)

EMBEDDED_EXTRACTION_FAILED_WARNING = (
    "<!-- extraction-warning: embedded text extraction failed on page {page_number}; "
    "page content is incomplete; retry extraction or enable OCR fallback -->"
)

TABLE_DETECTION_FAILED_WARNING = (
    "<!-- extraction-warning: table detection failed on page {page_number}; "
    "prose-only output may omit table structure; retry extraction -->"
)

EMPTY_OCR_MARKER = (
    "<!-- extraction: local-ocr — empty OCR result; page image-only or unreadable; "
    "visually verify render -->"
)

CHART_GRID_TABLE_WARNING = (
    "<!-- extraction-warning: table reconstructed from chart-grid region; "
    "cell associations unreliable -->"
)

LOW_CONFIDENCE_MARKER_PREFIX = "<!-- extraction-confidence: low"

LOW_CONFIDENCE_MARKER_WITH_IMAGE_TEMPLATE = (
    "<!-- extraction-confidence: low ({conf_val}%) — scanned/low-quality page; "
    "visually verify against {fallback_filename} -->"
)

LOW_CONFIDENCE_MARKER_WITHOUT_IMAGE_TEMPLATE = (
    "<!-- extraction-confidence: low ({conf_val}%) — scanned/low-quality page; "
    "visually verify render -->"
)


def has_type3_font_warning(text: str) -> bool:
    """Return whether embedded text was marked unsafe for a missing Type3 map.

    Args:
        text: Extracted page text or Markdown content to inspect.

    Returns:
        bool: True if the Type 3 font warning marker is present, False otherwise.
    """
    return TYPE3_FONT_WARNING in text


def has_unmapped_glyph_warning(text: str) -> bool:
    """Return whether page text carries the unmapped-glyph warning marker.

    Matches the complete extraction-warning comment envelope rather than loose
    substrings to avoid false positives on body text discussing unmapped glyphs.

    Args:
        text: Extracted page text or Markdown content to inspect.

    Returns:
        bool: True if the unmapped-glyph warning marker is present, False otherwise.
    """
    return (
        "<!-- extraction-warning: " in text and "block(s) with unmapped glyphs" in text
    )


# Machine-readable extraction verdict (agent-friendliness): stable marker
# substring → warning-type-key mapping. Keys mirror the warning detectors
# and stable marker prefixes. warning_counts counts PAGES carrying each
# key (not marker occurrences), so agents can branch on presence without
# parsing prose.
_WARNING_TYPE_MARKERS: tuple[tuple[str, str], ...] = (
    ("type3", TYPE3_FONT_WARNING),
    ("unmapped_glyphs", "block(s) with unmapped glyphs"),
    ("ocr_timeout", "extraction-warning: OCR timed out or failed on page "),
    (
        "ocr_page_render_failed",
        "extraction-warning: OCR could not load or render page ",
    ),
    ("ocr_backend_unavailable", "extraction-warning: OCR backend"),
    ("low_confidence", LOW_CONFIDENCE_MARKER_PREFIX),
    ("empty_ocr", EMPTY_OCR_MARKER),
    ("chart_grid_table", CHART_GRID_TABLE_WARNING),
    (
        "embedded_extraction_failed",
        "extraction-warning: embedded text extraction failed on page ",
    ),
    ("table_detection_failed", "extraction-warning: table detection failed on page "),
)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def summarize_page_warnings(
    pages: list[tuple[int, str]],
) -> tuple[list[int], dict[str, int]]:
    """Map per-page extraction markers to warned pages and per-type counts.

    A marker counts only when its prefix appears inside a complete
    ``<!-- ... -->`` comment, never as a loose substring of body prose.
    This keeps a page that merely quotes warning text (for example a
    document discussing extraction warnings) from inflating the summary.

    Args:
        pages: List of (page_number, page_text) tuples for the extraction.

    Returns:
        Tuple of (pages_with_warnings, warning_counts): the sorted
        1-indexed pages whose text carries at least one marker from
        ``_WARNING_TYPE_MARKERS`` inside a complete comment, and a mapping
        of warning-type key to the number of pages carrying it.
    """
    warned: list[int] = []
    counts: dict[str, int] = {}
    for page_number, text in pages:
        comments = _COMMENT_RE.findall(text)
        hits = sorted(
            {
                key
                for key, marker in _WARNING_TYPE_MARKERS
                if any(marker in comment for comment in comments)
            }
        )
        if hits:
            warned.append(page_number)
            for key in hits:
                counts[key] = counts.get(key, 0) + 1
    return warned, counts


def _extraction_summary_body(
    pages_with_warnings: list[int], warning_counts: dict[str, int]
) -> str:
    """Return the machine-readable verdict body shared by both emissions.

    Args:
        pages_with_warnings: Sorted 1-indexed pages carrying warnings.
        warning_counts: Mapping of warning-type key to warned-page count.

    Returns:
        str: The ``pages_with_warnings=[...] warning_counts={...}`` body.
    """
    pages_part = "[" + ", ".join(str(p) for p in pages_with_warnings) + "]"
    counts_part = (
        "{"
        + ", ".join(f"{k}:{warning_counts[k]}" for k in sorted(warning_counts))
        + "}"
    )
    return f"pages_with_warnings={pages_part} warning_counts={counts_part}"


def format_extraction_summary(
    pages_with_warnings: list[int], warning_counts: dict[str, int]
) -> str:
    """Format the machine-readable extraction verdict as an HTML comment.

    Always formats the line; the caller decides whether to emit it (the
    extractor places it as line 1 of the Markdown only when ``include_summary``
    is set). The empty case is
    ``<!-- extraction-summary: pages_with_warnings=[] warning_counts={} -->``
    so opted-in agents branch on presence, not absence.

    Args:
        pages_with_warnings: Sorted 1-indexed pages carrying warnings.
        warning_counts: Mapping of warning-type key to warned-page count.

    Returns:
        str: The ``<!-- extraction-summary: ... -->`` comment line.
    """
    return f"<!-- extraction-summary: {_extraction_summary_body(pages_with_warnings, warning_counts)} -->"


_SUMMARY_LINE_PREFIX = "<!-- extraction-summary: "


def strip_extraction_summary(text: str) -> str:
    """Remove the leading summary comment line and its blank separator.

    Args:
        text: Markdown whose first line may be the summary comment.

    Returns:
        str: ``text`` without that line and the blank line after it; unchanged
        when it does not start with the summary comment.
    """
    if not text.startswith(_SUMMARY_LINE_PREFIX):
        return text
    return text.partition("\n\n")[2]


__all__ = [
    "CHART_GRID_TABLE_WARNING",
    "EMPTY_OCR_MARKER",
    "EMBEDDED_EXTRACTION_FAILED_WARNING",
    "LOW_CONFIDENCE_MARKER_PREFIX",
    "LOW_CONFIDENCE_MARKER_WITH_IMAGE_TEMPLATE",
    "LOW_CONFIDENCE_MARKER_WITHOUT_IMAGE_TEMPLATE",
    "OCR_BACKEND_UNAVAILABLE_WARNING",
    "OCR_TIMEOUT_WARNING",
    "OCR_PAGE_RENDER_FAILED_WARNING",
    "TYPE3_FONT_WARNING",
    "TABLE_DETECTION_FAILED_WARNING",
    "UNMAPPED_GLYPH_WARNING",
    "_WARNING_TYPE_MARKERS",
    "_extraction_summary_body",
    "strip_extraction_summary",
    "format_extraction_summary",
    "has_type3_font_warning",
    "has_unmapped_glyph_warning",
    "summarize_page_warnings",
]
