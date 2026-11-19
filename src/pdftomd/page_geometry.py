"""Page geometry intake: one PyMuPDF page read into typed page values."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from pdftomd.font_semantics import (
    find_glyph_evidence,
    restyle_characters,
    unresolved_block_count,
)
from pdftomd.fonts import (
    get_fonts_with_to_unicode,
    is_font_in_to_unicode_set,
    page_uses_unsafe_type3_fonts,
)
from pdftomd.links import read_link_annotations
from pdftomd.page_model import (
    Char,
    DrawnPath,
    ImageBlock,
    PageGeometry,
    PathSegment,
    SourceLine,
    Span,
)
from pdftomd.types import BlockType

if TYPE_CHECKING:
    from pdftomd.font_semantics import GlyphKey
    from pdftomd.geometry import BBox
    from pdftomd.page_model import PathPaint, SegmentKind

_PAINTS: Final[dict[str, PathPaint]] = {
    "f": "fill",
    "s": "stroke",
    "fs": "fill_stroke",
}
_SEGMENT_KINDS: Final[dict[str, SegmentKind]] = {
    "l": "line",
    "c": "curve",
    "re": "rect",
    "qu": "quad",
}


def _bbox(value: Any) -> BBox:
    return (float(value[0]), float(value[1]), float(value[2]), float(value[3]))


def _rect_bbox(rect: Any) -> BBox:
    return (float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1))


def _dict_text(text: str) -> str:
    """Substitute U+FFFD for lone surrogates, as MuPDF's ``dict`` output does."""
    return "".join(
        "\ufffd" if 0xD800 <= ord(character) <= 0xDFFF else character
        for character in text
    )


def _segment(item: Any) -> PathSegment | None:
    kind = _SEGMENT_KINDS.get(item[0])
    if kind == "line" or kind == "curve":
        xs = [float(point.x) for point in item[1:]]
        ys = [float(point.y) for point in item[1:]]
        return PathSegment(kind, (min(xs), min(ys), max(xs), max(ys)))
    if kind == "rect":
        return PathSegment(kind, _rect_bbox(item[1]))
    if kind == "quad":
        return PathSegment(kind, _rect_bbox(item[1].rect))
    return None


def _drawn_path(index: int, drawing: dict[str, Any]) -> DrawnPath | None:
    paint = _PAINTS.get(drawing.get("type", ""))
    rect = drawing.get("rect")
    if paint is None or rect is None:
        return None
    fill = drawing.get("fill")
    stroke = drawing.get("color")
    segments = (_segment(item) for item in drawing.get("items") or ())
    return DrawnPath(
        id=index,
        bbox=_rect_bbox(rect),
        paint=paint,
        fill=None if fill is None else tuple(float(value) for value in fill),
        fill_opacity=drawing.get("fill_opacity"),
        stroke=None if stroke is None else tuple(float(value) for value in stroke),
        stroke_opacity=drawing.get("stroke_opacity"),
        width=drawing.get("width"),
        segments=tuple(segment for segment in segments if segment is not None),
    )


def read_drawn_paths(page: Any) -> tuple[DrawnPath, ...] | None:
    """Return the page's vector drawings as typed paths, or None on failure.

    Drawings without a known paint type or bounding box are skipped. Any
    exception while reading or converting drawings yields None.
    """
    try:
        drawings = [d for d in page.get_drawings() or [] if isinstance(d, dict)]
        return tuple(
            path
            for index, drawing in enumerate(drawings)
            if (path := _drawn_path(index, drawing)) is not None
        )
    except Exception:
        return None


def read_page_geometry(page: Any, document: Any) -> PageGeometry:
    """Read a page's characters, spans, lines, images and drawn paths.

    Text comes from one ``rawdict`` read with images. Proven glyph
    replacements apply to characters by origin key; a lone surrogate reads as
    U+FFFD, as in ``dict`` output. Drawings without a known paint type or
    bounding box are skipped.

    Raises:
        pymupdf.mupdf.FzErrorBase: If MuPDF cannot read the page's structured
            text. MuPDF and I/O errors (``OSError``) from that read propagate
            unchanged, as does ``KeyError`` for a line or span missing a
            required key.
    """
    import pymupdf

    raw = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_IMAGES)
    blocks: list[dict[str, Any]] = (
        raw.get("blocks", []) if isinstance(raw, dict) else []
    )
    to_unicode = get_fonts_with_to_unicode(page, document)
    has_to_unicode: dict[str, bool] = {}
    findings = find_glyph_evidence(
        page,
        document,
        [
            [
                "".join(char["c"] for char in span.get("chars", []))
                for line in block.get("lines", [])
                for span in line.get("spans", [])
            ]
            for block in blocks
        ],
        style=True,
    )

    chars: list[Char] = []
    spans: list[Span] = []
    lines: list[SourceLine] = []
    images: list[ImageBlock] = []
    applied: set[GlyphKey] = set()
    for index, block in enumerate(blocks):
        block_no = block.get("number", index)
        if block.get("type", BlockType.TEXT) == BlockType.IMAGE:
            images.append(
                ImageBlock(
                    block_no=block_no,
                    bbox=_bbox(block.get("bbox", (0, 0, 0, 0))),
                    ext=block.get("ext", "png"),
                    data=block.get("image"),
                )
            )
            continue
        for line in block.get("lines", []):
            line_id = len(lines)
            lines.append(
                SourceLine(
                    id=line_id,
                    block_no=block_no,
                    bbox=_bbox(line["bbox"]),
                    direction=(float(line["dir"][0]), float(line["dir"][1])),
                )
            )
            for span in line.get("spans", []):
                span_id = len(spans)
                font = span.get("font", "")
                if font not in has_to_unicode:
                    has_to_unicode[font] = is_font_in_to_unicode_set(font, to_unicode)
                spans.append(
                    Span(
                        id=span_id,
                        line_id=line_id,
                        block_no=block_no,
                        font=font,
                        size=float(span["size"]),
                        flags=int(span["flags"]),
                        has_to_unicode=has_to_unicode[font],
                        bbox=_bbox(span["bbox"]),
                        origin=(float(span["origin"][0]), float(span["origin"][1])),
                    )
                )
                characters = span.get("chars", [])
                restyled = (
                    restyle_characters(
                        [(char["c"], char["origin"]) for char in characters],
                        findings.replacements,
                    )
                    if findings.replacements
                    else None
                )
                replacements: tuple[str | None, ...] = (None,) * len(characters)
                if restyled is not None:
                    replacements, span_keys = restyled
                    applied.update(span_keys)
                for char, replacement in zip(characters, replacements, strict=True):
                    chars.append(
                        Char(
                            text=(
                                _dict_text(char["c"])
                                if replacement is None
                                else replacement
                            ),
                            bbox=_bbox(char["bbox"]),
                            origin=(float(char["origin"][0]), float(char["origin"][1])),
                            span_id=span_id,
                        )
                    )

    paths = read_drawn_paths(page)
    return PageGeometry(
        page_number=page.number + 1,
        width=float(page.rect.width),
        height=float(page.rect.height),
        chars=tuple(chars),
        spans=tuple(spans),
        lines=tuple(lines),
        images=tuple(images),
        paths=() if paths is None else paths,
        drawings_ok=paths is not None,
        type3_unsafe=page_uses_unsafe_type3_fonts(page, document),
        unresolved_glyph_blocks=unresolved_block_count(findings, blocks, applied),
        links=read_link_annotations(page, document),
    )


__all__ = ["read_drawn_paths", "read_page_geometry"]
