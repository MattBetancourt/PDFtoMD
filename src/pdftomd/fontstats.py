"""Document-wide typographical statistics: base font discovery and heading tier clustering."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from typing import Any

from pdftomd.fonts import is_tex_bold_font
from pdftomd.heading_sequences import (
    SequenceItem,
    SequenceLine,
    find_heading_sequences,
    mostly_bold,
    sequence_items,
)
from pdftomd.page_model import DocumentFontStats
from pdftomd.types import BlockType


@dataclass(frozen=True, slots=True)
class _SpacingLine:
    """An untagged native source line in the statistics-only preparation view."""

    page: int
    baseline: float
    items: tuple[SequenceItem, ...]

    @property
    def text(self) -> str:
        return "".join(item.text for item in self.items).strip()


def _caption_spacing_threshold(lines: list[_SpacingLine], base: float) -> float:
    """Port heading-prepared sampling without changing emitted heading inputs.

    pdf-inspector ef52f77 preprocess.rs65-147 precedes analysis.rs494-533.
    Its font tiers (analysis.rs692-818) belong to this derived view only;
    native heading tiers, numbered sequences and accepted wrap guards keep
    their original input. Native structure roles are unavailable here, so the
    source's optional tagged-heading branch has no input. Layout and drop-cap
    preprocessing remain native, outside this heading-premerge adaptation.
    """
    sizes = sorted(
        (
            line.items[0].size
            for line in lines
            if line.items[0].size / base >= 1.2 and any(c.isalpha() for c in line.text)
        ),
        reverse=True,
    )
    if not sizes:
        sizes = sorted(
            (
                line.items[0].size
                for line in lines
                if line.items[0].bold
                and line.items[0].size / base >= 1.05
                and any(c.isalpha() for c in line.text)
            ),
            reverse=True,
        )
    tiers: list[float] = []
    for size in sizes:
        if not any(abs(size - tier) < 0.5 for tier in tiers):
            tiers.append(size)
    tiers = tiers[:4]

    def _level(line: _SpacingLine) -> int | None:
        size = line.items[0].size
        ratio = size / base
        if ratio < 1.2 and not (ratio >= 1.05 and mostly_bold(line.items) and tiers):
            return None
        for n, tier in enumerate(tiers):
            if abs(size - tier) < 0.5:
                return n + 1
        if ratio < 1.2:
            return None
        if tiers:
            return min(len(tiers) + 1, 4) if ratio >= 1.5 else None
        if ratio >= 2:
            return 1
        if ratio >= 1.5:
            return 2
        return 3 if ratio >= 1.25 else 4

    prepared: list[_SpacingLine] = []
    for line in lines:
        if prepared:
            previous = prepared[-1]
            gap = line.baseline - previous.baseline
            previous_level, line_level = _level(previous), _level(line)
            short = len(previous.text.split()) + len(line.text.split()) <= 20
            same_page = previous.page == line.page
            tiered = (
                line_level is not None
                and line_level == previous_level
                and 0 < gap < line.items[0].size * 2
            )
            lowercase = (
                previous_level is None
                and line_level is None
                and all(item.bold for item in previous.items + line.items)
                and 0 < gap < line.items[0].size * 1.6
                and line.text[:1].islower()
                and not previous.text.endswith((".", ":", ";", "!", "?"))
            )
            if same_page and short and (tiered or lowercase):
                first = replace(line.items[0], text=" " + line.items[0].text.lstrip())
                prepared[-1] = replace(
                    previous, items=previous.items + (first,) + line.items[1:]
                )
                continue
        prepared.append(line)
    gaps = [
        following.baseline - previous.baseline
        for previous, following in zip(prepared, prepared[1:], strict=False)
        if previous.page == following.page
        and 0 < following.baseline - previous.baseline < base * 10
    ]
    if len(gaps) < 5:
        return base * 1.8
    return max(sorted(gaps)[len(gaps) // 2] * 1.3, base * 1.5)


def is_purely_numeric(text: str) -> bool:
    """Return True if text contains only digits, whitespace, and punctuation without letters."""
    stripped = text.strip()
    if not stripped:
        return True
    return not any(c.isalpha() for c in stripped)


def discover_base_font_size(items: list[dict[str, Any]]) -> float:
    """Discover document-wide base body font size with footnote skew correction (Stage 1).

    Accumulates character-weighted font size frequencies across all items.
    If a high fraction of candidate prose lines (>= 30 characters containing
    standard lowercase prose words) exceed the modal size, recalibrates to
    the dominant font size of those prose lines.

    Args:
        items: List of dictionaries containing 'text' and 'size'.

    Returns:
        float: Estimated base font size in points (e.g. 10.0).
    """
    if not items:
        return 10.0

    size_counts: Counter[float] = Counter()
    for item in items:
        if not isinstance(item, dict):
            continue
        text = item.get("text") or ""
        raw_size = item.get("size")
        if raw_size is None:
            continue
        try:
            size = round(float(raw_size), 1)
        except (ValueError, TypeError):
            continue
        chars = len(re.sub(r"\s+", "", text))
        if chars == 0:
            continue
        size_counts[size] += chars

    if not size_counts:
        return 10.0

    base_size = max(size_counts, key=lambda s: size_counts[s])

    # Footnote correction:
    # Inspect lines with >= 30 characters containing standard lowercase prose words
    candidate_lines: list[tuple[float, str, int]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        text = item.get("text") or ""
        stripped = text.strip()
        if len(stripped) < 30:
            continue
        raw_size = item.get("size")
        if raw_size is None:
            continue
        try:
            size = round(float(raw_size), 1)
        except (ValueError, TypeError):
            continue
        words = re.findall(r"\b[a-z]{3,}\b", stripped)
        if len(words) >= 3:
            chars = len(re.sub(r"\s+", "", stripped))
            candidate_lines.append((size, stripped, chars))

    if candidate_lines:
        lines_above = [cl for cl in candidate_lines if cl[0] > base_size + 0.25]
        if len(lines_above) / len(candidate_lines) >= 0.3:
            prose_counts: Counter[float] = Counter()
            for cl_size, _, cl_chars in lines_above:
                prose_counts[cl_size] += cl_chars
            if prose_counts:
                recalibrated = max(prose_counts, key=lambda s: prose_counts[s])
                if recalibrated > base_size:
                    base_size = recalibrated

    return base_size


def cluster_heading_tiers(
    items_or_sizes: list[dict[str, Any]] | list[float],
    base_size: float,
    *,
    tolerance: float = 0.5,
    max_tiers: int = 4,
    heading_ratio: float = 1.2,
    bold_ratio: float = 1.05,
) -> list[list[float]]:
    """Cluster distinct heading font sizes into ordered tiers (H1-H4) (Stage 2).

    Gathers candidate lines satisfying font_size / base_size >= 1.2, explicitly
    filtering out purely numeric lines (page numbers, folios, solitary dates).
    Bold lines at body size (>= 1.05x) join as their own tier so TeX-style
    section titles (CMBX at 1.0x) emit even when sized tiers exist.
    Clusters distinct sizes within tolerance (0.5pt) in descending order up to
    max_tiers (4 tiers: H1..H4). If no font sizes reach heading_ratio (1.2x),
    applies bold fallback clustering bold lines having ratio >= bold_ratio (1.05x).

    Args:
        items_or_sizes: List of item dicts or numeric font sizes.
        base_size: Base body font size in points.
        tolerance: Distance threshold in points for grouping sizes (default 0.5).
        max_tiers: Maximum heading levels (default 4 -> H1..H4).
        heading_ratio: Threshold multiplier over base_size (default 1.2).
        bold_ratio: Threshold multiplier for bold lines (default 1.05).

    Returns:
        list[list[float]]: Clustered tiers ordered from highest font size (Tier 0) downwards.
    """
    if not items_or_sizes or base_size <= 0:
        return []

    sizes_to_cluster: list[float] = []

    if items_or_sizes and isinstance(items_or_sizes[0], dict):
        cand_sizes: list[float] = []
        bold_cand_sizes: list[float] = []
        for item in items_or_sizes:
            if not isinstance(item, dict):
                continue
            text = item.get("text") or ""
            if is_purely_numeric(text):
                continue
            raw_size = item.get("size")
            if raw_size is None:
                continue
            try:
                sz = float(raw_size)
            except (ValueError, TypeError):
                continue
            ratio = sz / base_size
            if ratio >= heading_ratio - 1e-4:
                cand_sizes.append(sz)
            if item.get("is_bold") and ratio >= 0.99:
                bold_cand_sizes.append(sz)
        if cand_sizes:
            sizes_to_cluster = cand_sizes + [
                s
                for s in bold_cand_sizes
                if s / base_size < heading_ratio - 1e-4 and s / base_size >= 0.99
            ]
        elif bold_cand_sizes:
            sizes_to_cluster = bold_cand_sizes
        else:
            return []
    else:
        raw_sizes = [float(s) for s in items_or_sizes if isinstance(s, (int, float))]
        cand = [s for s in raw_sizes if s / base_size >= heading_ratio - 1e-4]
        if cand:
            sizes_to_cluster = cand
        else:
            bold_cand = [s for s in raw_sizes if s / base_size >= bold_ratio - 1e-4]
            if bold_cand:
                sizes_to_cluster = bold_cand
            else:
                return []

    unique_sorted = sorted(set(sizes_to_cluster), reverse=True)
    clusters: list[list[float]] = []
    for s in unique_sorted:
        placed = False
        for cluster in clusters:
            if abs(cluster[0] - s) <= tolerance or abs(cluster[-1] - s) <= tolerance:
                cluster.append(s)
                placed = True
                break
        if not placed and len(clusters) < max_tiers:
            clusters.append([s])

    return clusters


def _read_document_lines(
    doc: Any, page_numbers: list[int] | None, *, sequences: bool
) -> tuple[list[dict[str, Any]], list[SequenceLine], list[_SpacingLine]]:
    """Read each selected page's structured-text lines once.

    Returns the per-line font-statistics items and, with ``sequences``, the
    same lines' spans for the numbered heading-sequence pass, so that pass
    needs no read of its own.
    """
    line_items: list[dict[str, Any]] = []
    sequence_lines: list[SequenceLine] = []
    spacing_lines: list[_SpacingLine] = []
    selected_pages = page_numbers or list(range(1, len(doc) + 1))

    for page_number in selected_pages:
        try:
            page = doc[page_number - 1]
            d = page.get_text("dict")
            for b in d.get("blocks", []):
                if b.get("type", BlockType.TEXT) != BlockType.TEXT:
                    continue
                for line in b.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    text = "".join(s.get("text", "") for s in spans).strip()
                    if not text:
                        continue
                    dominant_size = max(
                        (s.get("size", 10.0) for s in spans), default=10.0
                    )

                    def _is_s_bold(s: dict[str, Any]) -> bool:
                        fl = s.get("flags", 0)
                        fnt = s.get("font", "").lower()
                        if fl & 16:
                            return True
                        if any(
                            w in fnt
                            for w in ("bold", "black", "heavy", "semibold", "bld")
                        ):
                            return True
                        return is_tex_bold_font(s.get("font", ""))

                    is_bold = any(
                        _is_s_bold(s) for s in spans if s.get("text", "").strip()
                    )
                    line_items.append(
                        {
                            "text": text,
                            "size": dominant_size,
                            "is_bold": is_bold,
                            "bbox": line.get("bbox", (0, 0, 0, 0)),
                            "page": page_number,
                        }
                    )
                    if sequences:
                        items = sequence_items(spans)
                        sequence_lines.append(SequenceLine(page_number, items))
                        if items:
                            first = next(s for s in spans if s.get("text", "").strip())
                            spacing_lines.append(
                                _SpacingLine(
                                    page_number, float(first["origin"][1]), items
                                )
                            )
        except Exception:
            continue

    return line_items, sequence_lines, spacing_lines


def extract_document_statistics(
    doc: Any,
    page_numbers: list[int] | None = None,
) -> DocumentFontStats:
    """Return the selected pages' font statistics and numbered heading sequences.

    One structured-text read per page feeds the body size, the heading tiers
    and :func:`find_heading_sequences`. A failed sequence pass degrades to no
    sequences; a failed read degrades as :func:`extract_document_font_stats`.
    """
    if doc is None:
        return DocumentFontStats(10.0, ())
    try:
        line_items, sequence_lines, spacing_lines = _read_document_lines(
            doc, page_numbers, sequences=True
        )
    except Exception:
        return DocumentFontStats(10.0, ())
    base_size = discover_base_font_size(line_items)
    heading_tiers = cluster_heading_tiers(line_items, base_size)
    try:
        sequences = find_heading_sequences(sequence_lines, base_size)
    except Exception:
        sequences = frozenset()
    return DocumentFontStats(
        base_size,
        tuple(tuple(tier) for tier in heading_tiers),
        sequences,
        _caption_spacing_threshold(spacing_lines, base_size),
    )


def extract_document_font_stats(
    doc: Any,
    page_numbers: list[int] | None = None,
) -> tuple[float, list[list[float]]]:
    """Discover document-wide base font size and cluster heading tiers from a PyMuPDF document."""
    if doc is None:
        return 10.0, []
    try:
        line_items, _, _ = _read_document_lines(doc, page_numbers, sequences=False)
    except Exception:
        return 10.0, []

    base_size = discover_base_font_size(line_items)
    heading_tiers = cluster_heading_tiers(line_items, base_size)
    return base_size, heading_tiers


__all__ = [
    "cluster_heading_tiers",
    "discover_base_font_size",
    "extract_document_font_stats",
    "extract_document_statistics",
    "is_purely_numeric",
]
