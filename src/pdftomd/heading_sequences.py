"""Numbered heading sequences across the selected document.

Ports the numbering-hierarchy branch of pdf-inspector
``classify_heading_sequences`` (``src/markdown/heading.rs`` L329-L504 at
``ef52f77``): numbered lines of one visual style whose numbers are parent
and child (``2.2`` and ``2.2.1``), set apart from each other, are section
headings even when no line-local rule sees them. The evidence spans pages,
so it is collected before page dispatch from the font-statistics read.

Departures from the peer, each recorded in ``docs/decisions.md``:

- The number parser also accepts a bare decimal number of two or more
  components (``2.2.1 Title``). This extends ``parse_numbering`` (heading.rs
  L156-L181) as pdf-inspector's own ``starts_with_numbering_prefix``
  (``analysis.rs`` L220-L245, which states it mirrors that parser) does.
- The peer's ``excluded_lines`` input (wrapped bold paragraphs, chart labels
  and tagged non-heading roles) does not exist before page analysis; the
  page classifier applies its paragraph-break, veto and list-member guards
  instead, and never promotes a row of a ``chart`` region (the candidate
  side of the peer's chart-label exclusion). The peer's wrapped-bold merge pre-step
  (``merge_wrapped_bold_heading_groups``, ``convert.rs`` L331 and
  L787-L795) is skipped for the same reason.
- The heading level is the bold-path level, not the peer's numbering depth
  (``sequence_level``, heading.rs L310-L321). Levels here derive from the
  document's size tiers, and a depth level equals or outranks a sized
  parent (a title tier pushes ``2.2 Methods`` to the level ``2.2.1`` has by
  depth); the source-built control is
  ``test_numbered_subheading_ranks_below_its_sized_parents``.
- The displaced-sidebar branch of the same function is not ported.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from pdftomd.page_model import SequenceHeading
from pdftomd.text_lines import is_bold_font

if TYPE_CHECKING:
    from collections.abc import Sequence

# pdf-inspector heading.rs L18-L21.
_X_BUCKET_POINTS: Final = 24.0
_MIN_FONT_RATIO: Final = 0.72
_MAX_SEQUENCE_DENSITY_PERCENT: Final = 20
_MIN_SEQUENCE_GROUP_CAP: Final = 4
# pdf-inspector heading.rs L427: a numbered line supports a hierarchy at this
# ratio to the body size, or in a bold non-body font.
_SUPPORT_SIZE_RATIO: Final = 1.05
# pdf-inspector heading.rs L204-L211: parent and child are sections, not a
# nested list, on different pages or this many lines apart.
_MIN_SECTION_LINE_DISTANCE: Final = 3
_NUMBER_DELIMITERS: Final = ".):"
_NUMBER_CHARS: Final = "0123456789."
_ROMAN_VALUES: Final = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
# pdf-inspector classify.rs L8-L27.
_CAPTION_PREFIXES: Final = (
    "Figura ",
    "Fig. ",
    "Fig ",
    "Tabela ",
    "Source:",
    "Fonte:",
    "Source ",
    "Fonte ",
    "Note:",
    "Nota:",
    "Chart ",
    "Gráfico ",
    "Graph ",
    "Diagram ",
    "Image ",
    "Imagem ",
    "Photo ",
    "Foto ",
)
_BULLET_MARKERS: Final = ("• ", "● ", "○ ", "◦ ", "- ", "* ")
_MATH_OPERATORS: Final = "=<>≤≥≪≫≈≠±∑∫√∝"
# pdf-inspector analysis.rs L263-L266 and L384-L385.
_MINOR_WORDS: Final = frozenset(
    (
        "a",
        "an",
        "the",
        "of",
        "and",
        "or",
        "for",
        "to",
        "in",
        "on",
        "at",
        "by",
        "with",
        "from",
        "as",
        "is",
        "are",
        "that",
        "than",
        "into",
    )
)
_DANGLING_TAILS: Final = frozenset(
    ("equals", "denotes", "implies", "satisfies", "signifies")
)


@dataclass(frozen=True, slots=True)
class SequenceItem:
    """One non-blank span of a line: text, font, size, boldness and left edge."""

    text: str
    font: str
    size: float
    bold: bool
    x: float


@dataclass(frozen=True, slots=True)
class SequenceLine:
    """One text line of the selected document, in reading order."""

    page_number: int
    items: tuple[SequenceItem, ...]

    @property
    def text(self) -> str:
        """The line's text as its spans spell it."""
        return "".join(item.text for item in self.items).strip()


@dataclass(frozen=True, slots=True)
class _Candidate:
    index: int
    size: float
    style: tuple[str, int, bool]
    numbering: tuple[str, tuple[int, ...]] | None


def _is_digits(text: str) -> bool:
    return bool(text) and all(char in "0123456789" for char in text)


def _weight(item: SequenceItem) -> int:
    return max(len(item.text.strip()), 1)


def dominant_font(items: Sequence[SequenceItem]) -> str:
    """Character-weighted font of a line; ties go to the smaller name.

    pdf-inspector heading.rs L44-L56.
    """
    weights: dict[str, int] = {}
    for item in items:
        weights[item.font] = weights.get(item.font, 0) + _weight(item)
    return min(weights, key=lambda font: (-weights[font], font)) if weights else ""


def x_bucket(items: Sequence[SequenceItem]) -> int:
    """The line's left edge in 24 pt buckets (pdf-inspector heading.rs L18)."""
    return math.floor(items[0].x / _X_BUCKET_POINTS + 0.5)


def _dominant_size(items: Sequence[SequenceItem]) -> float:
    """Character-weighted size in tenths of a point; ties go to the larger.

    pdf-inspector heading.rs L65-L78.
    """
    weights: dict[int, int] = {}
    for item in items:
        bucket = math.floor(item.size * 10.0 + 0.5)
        weights[bucket] = weights.get(bucket, 0) + _weight(item)
    return max(weights, key=lambda bucket: (weights[bucket], bucket)) / 10.0


def mostly_bold(items: Sequence[SequenceItem]) -> bool:
    """Whether bold characters are at least half the line's characters.

    pdf-inspector analysis.rs L755-L761 (``line_is_mostly_bold``).
    """
    total = sum(len(item.text.strip()) for item in items)
    bold = sum(len(item.text.strip()) for item in items if item.bold)
    return total > 0 and bold * 2 >= total


def _body_font(lines: Sequence[SequenceLine]) -> str | None:
    """Most common font of non-bold characters (heading.rs L80-L97)."""
    weights: dict[str, int] = {}
    for line in lines:
        for item in line.items:
            if not item.bold:
                weights[item.font] = weights.get(item.font, 0) + len(item.text.strip())
    return min(weights, key=lambda font: (-weights[font], font)) if weights else None


def _roman_value(token: str) -> int | None:
    """Value of an uppercase I/V/X/L/C numeral (heading.rs L132-L154)."""
    if not token or len(token) > 8 or any(char not in _ROMAN_VALUES for char in token):
        return None
    values = [_ROMAN_VALUES[char] for char in token]
    total = 0
    for position, value in enumerate(values):
        following = values[position + 1] if position + 1 < len(values) else 0
        total += -value if value < following else value
    return total if total > 0 else None


def _decimal_parts(token: str) -> tuple[int, ...] | None:
    parts = token.split(".")
    if all(_is_digits(part) and len(part) <= 3 for part in parts):
        return tuple(int(part) for part in parts)
    return None


def _parse_numbering(text: str) -> tuple[str, tuple[int, ...]] | None:
    """Parse a leading section number into its kind and components.

    pdf-inspector ``parse_numbering`` (heading.rs L156-L181) requires a
    trailing ``.``, ``)`` or ``:`` on the first word. Departure: a bare
    decimal number of two or more components (``2.2.1 Title``) is accepted
    too, extending the parser as ``starts_with_numbering_prefix`` does
    (analysis.rs L220-L245, which mirrors ``parse_numbering``); a bare
    single number stays prose.
    """
    words = text.split()
    if not words:
        return None
    first = words[0]
    token = first.rstrip(_NUMBER_DELIMITERS)
    if not token:
        return None
    delimited = first[-1] in _NUMBER_DELIMITERS
    decimal = _decimal_parts(token)
    if decimal is not None:
        return ("decimal", decimal) if delimited or len(decimal) >= 2 else None
    if not delimited:
        return None
    roman = _roman_value(token)
    return ("roman", (roman,)) if roman is not None else None


def _has_additional_decimal_numbering(text: str) -> bool:
    """Whether a later word is another dotted number (heading.rs L183-L194)."""
    for word in text.split()[1:]:
        start, end = 0, len(word)
        while start < end and word[start] not in _NUMBER_CHARS:
            start += 1
        while end > start and word[end - 1] not in _NUMBER_CHARS:
            end -= 1
        parts = [part for part in word[start:end].split(".") if part]
        if len(parts) >= 2 and all(_is_digits(part) for part in parts):
            return True
    return False


def _is_caption_line(text: str) -> bool:
    """Port pdf-inspector ``is_caption_line`` (classify.rs L4-L65)."""
    if text.startswith(_CAPTION_PREFIXES):
        return True
    lowered = text.lower()
    for prefix in ("figure ", "table "):
        if lowered.startswith(prefix):
            rest = lowered[len(prefix) :].lstrip()
            if rest[:1] in ("(", "#") or _is_digits(rest[:1]):
                return True
    return lowered.startswith("source:")


def _is_list_item(text: str) -> bool:
    """Port pdf-inspector ``is_list_item`` (classify.rs L84-L122)."""
    if text.startswith(_BULLET_MARKERS):
        return True
    lead = text[:5]
    if any(_is_digits(char) for char in lead):
        cuts = [cut for cut in (lead.find("."), lead.find(")")) if cut >= 0]
        if cuts and all(_is_digits(char) for char in lead[: min(cuts)]):
            return True
    if len(text) >= 2 and text[0].isascii() and text[0].isalpha() and text[1] in ".)":
        return True
    return len(text) >= 3 and text[0] == "(" and text[2] == ")"


def _is_toc_entry_line(text: str) -> bool:
    """Port pdf-inspector ``is_toc_entry_line`` (analysis.rs L181-L198)."""
    trimmed = text.rstrip()
    digits = 0
    while digits < len(trimmed) and _is_digits(trimmed[-1 - digits]):
        digits += 1
    if digits == 0 or digits > 4:
        return False
    before = trimmed[: len(trimmed) - digits].rstrip()
    return len(before) - len(before.rstrip(".")) >= 3


def _is_equation_number(word: str) -> bool:
    inner = word[1:-1]
    return (
        word[:1] == "(" and word[-1:] == ")" and len(inner) <= 3 and _is_digits(inner)
    )


def _looks_title_case(text: str) -> bool:
    """Port pdf-inspector ``looks_title_case`` (analysis.rs L262-L284)."""
    content = capitalized = 0
    for word in text.split():
        cleaned = "".join(char for char in word if char.isalpha())
        if not cleaned or cleaned.lower() in _MINOR_WORDS:
            continue
        content += 1
        capitalized += cleaned[0].isupper()
    return content == 0 or capitalized == content


def _is_heading_fragment(text: str) -> bool:
    """Port pdf-inspector ``is_heading_fragment`` (analysis.rs L286-L392)."""
    trimmed = text.rstrip()
    words = trimmed.split()
    first_alpha = next((char for char in trimmed if char.isalpha()), "")
    if len(words) <= 2 and first_alpha.islower():
        return True
    pieces = trimmed.split(" ")
    last = pieces[-1]
    if _is_equation_number(last):
        before = pieces[-2] if len(pieces) >= 2 else None
        if before is not None and _is_digits(before) and int(before) <= int(last[1:-1]):
            return True
        if (before is not None and before.endswith((",", ":"))) or any(
            char in _MATH_OPERATORS for char in trimmed
        ):
            return True
    if trimmed.endswith(":") and any(_is_equation_number(word) for word in words):
        return True
    if (
        words
        and not trimmed.endswith((".", "!", "?", ":", ";", ")", "]"))
        and not _looks_title_case(trimmed)
        and _parse_numbering(trimmed) is None
    ):
        tail = words[-1]
        start, end = 0, len(tail)
        while start < end and not tail[start].isalnum():
            start += 1
        while end > start and not tail[end - 1].isalnum():
            end -= 1
        return tail[start:end].lower() in _DANGLING_TAILS
    return False


def _title_like(text: str, *, numbered: bool, bold: bool) -> bool:
    """Port pdf-inspector ``title_like`` (heading.rs L271-L308)."""
    words = text.split()
    if (
        not 1 <= len(words) <= 12
        or not 4 <= len(text) <= 140
        or not any(char.isalpha() for char in text)
        or text.endswith((".", ",", ";"))
    ):
        return False
    if (
        text.startswith(_BULLET_MARKERS)
        or _is_caption_line(text)
        or _is_toc_entry_line(text)
        or _is_heading_fragment(text)
    ):
        return False
    if not numbered and _is_list_item(text):
        return False
    alpha_words = [word for word in words if any(char.isalpha() for char in word)]
    capitalized = sum(
        1
        for word in alpha_words
        if next(char for char in word if char.isalpha()).isupper()
    )
    return numbered or bold or capitalized * 2 >= max(len(alpha_words), 1)


def sequence_numbering(text: str, *, bold: bool) -> tuple[str, tuple[int, ...]] | None:
    """Return a title-like numbered line's number kind and components.

    The peer's text gates on a numbered candidate (heading.rs L359-L368):
    no second dotted number later in the line (a table row) and
    ``title_like``.

    Args:
        text: The line's text.
        bold: Whether most of the line's characters are bold.

    Returns:
        ``("decimal" | "roman", components)``, or None when the line is not
        a numbered heading candidate.
    """
    stripped = text.strip()
    numbering = _parse_numbering(stripped)
    if numbering is None or _has_additional_decimal_numbering(stripped):
        return None
    return numbering if _title_like(stripped, numbered=True, bold=bold) else None


def _candidate(index: int, line: SequenceLine, base_size: float) -> _Candidate | None:
    size = _dominant_size(line.items)
    if size < base_size * _MIN_FONT_RATIO:
        return None
    text = line.text
    bold = mostly_bold(line.items)
    numbering = sequence_numbering(text, bold=bold)
    if numbering is None and (
        _parse_numbering(text) is not None
        or not _title_like(text, numbered=False, bold=bold)
    ):
        return None
    style = (dominant_font(line.items), x_bucket(line.items), bold)
    return _Candidate(index, size, style, numbering)


@dataclass(slots=True)
class _Spread:
    """Where a set of numbered lines sit: page counts and line-index extremes."""

    pages: dict[int, int]
    total: int
    first: int
    last: int

    def partners(self, page_number: int, index: int) -> bool:
        """Whether one of these lines is set apart from the given line.

        True when any sits on another page, else when any is at least
        ``_MIN_SECTION_LINE_DISTANCE`` lines away on this page.
        """
        if self.total > self.pages.get(page_number, 0):
            return True
        return (
            index - self.first >= _MIN_SECTION_LINE_DISTANCE
            or self.last - index >= _MIN_SECTION_LINE_DISTANCE
        )


def _spread(entries: Sequence[tuple[int, int]]) -> _Spread:
    pages: dict[int, int] = {}
    for page_number, _ in entries:
        pages[page_number] = pages.get(page_number, 0) + 1
    indexes = [index for _, index in entries]
    return _Spread(pages, len(indexes), min(indexes), max(indexes))


def _supported_numbers(
    supported: Sequence[tuple[int, int, str, tuple[int, ...]]],
) -> set[tuple[int, str, tuple[int, ...]]]:
    """Return the ``(page, kind, parts)`` of lines with a hierarchy partner.

    ``supported`` holds ``(page, line index, kind, parts)`` of one style
    group. Two lines partner when their numbers are of one kind, one a
    proper prefix of the other, and they are set apart (different pages or
    three lines apart). Lines are bucketed by number and each bucket is
    compared with the merged lines of its ancestor and descendant numbers,
    so the work is linear in the lines and their number depth rather than
    quadratic in the lines.
    """
    buckets: dict[tuple[str, tuple[int, ...]], list[tuple[int, int]]] = {}
    for page_number, index, kind, parts in supported:
        buckets.setdefault((kind, parts), []).append((page_number, index))
    ancestors: dict[tuple[str, tuple[int, ...]], list[tuple[int, int]]] = {}
    descendants: dict[tuple[str, tuple[int, ...]], list[tuple[int, int]]] = {}
    for (kind, parts), entries in buckets.items():
        for length in range(1, len(parts)):
            parent = (kind, parts[:length])
            if parent in buckets:
                ancestors.setdefault((kind, parts), []).extend(buckets[parent])
                descendants.setdefault(parent, []).extend(entries)
    supported_numbers: set[tuple[int, str, tuple[int, ...]]] = set()
    for relatives in (ancestors, descendants):
        for bucket, others in relatives.items():
            spread = _spread(others)
            kind, parts = bucket
            for page_number, index in buckets[bucket]:
                if spread.partners(page_number, index):
                    supported_numbers.add((page_number, kind, parts))
    return supported_numbers


def find_heading_sequences(
    lines: Sequence[SequenceLine], base_size: float
) -> frozenset[SequenceHeading]:
    """Return the numbered lines a numbering hierarchy supports as headings.

    Candidates are title-like lines of at least 0.72x the body size, grouped
    by visual style (dominant font, 24 pt indent bucket, majority boldness).
    A group larger than a fifth of the document's lines (at least four) is
    skipped. Within a group, two numbered lines of one kind support each
    other when each is at least 1.05x the body size or bold in a non-body
    font, one number is a proper prefix of the other, and they sit on
    different pages or at least three lines apart.

    Args:
        lines: Text lines of the selected pages, in reading order.
        base_size: Document body font size in points.

    Returns:
        The supported lines, identified by page, number and style.
    """
    lines = [line for line in lines if line.items]
    if base_size <= 0 or not lines:
        return frozenset()
    body_font = _body_font(lines)
    groups: dict[tuple[str, int, bool], list[_Candidate]] = {}
    for index, line in enumerate(lines):
        candidate = _candidate(index, line, base_size)
        if candidate is not None:
            groups.setdefault(candidate.style, []).append(candidate)
    cap = max(
        len(lines) * _MAX_SEQUENCE_DENSITY_PERCENT // 100, _MIN_SEQUENCE_GROUP_CAP
    )
    found: set[SequenceHeading] = set()
    for (font, bucket, bold), group in groups.items():
        if not 2 <= len(group) <= cap:
            continue
        supported = [
            (lines[candidate.index].page_number, candidate.index, *candidate.numbering)
            for candidate in group
            if candidate.numbering is not None
            and (
                candidate.size >= base_size * _SUPPORT_SIZE_RATIO
                or (bold and font != body_font)
            )
        ]
        for page_number, kind, parts in _supported_numbers(supported):
            found.add(SequenceHeading(page_number, kind, parts, font, bold, bucket))
    return frozenset(found)


def sequence_items(spans: Sequence[dict[str, Any]]) -> tuple[SequenceItem, ...]:
    """Return a structured-text line's non-blank spans as sequence items.

    Args:
        spans: The line's PyMuPDF ``dict`` spans.

    Returns:
        One item per span with non-blank text, in span order.
    """
    return tuple(
        SequenceItem(
            span.get("text", ""),
            span.get("font", ""),
            float(span.get("size", 0.0)),
            is_bold_font(span.get("font", ""), span.get("flags", 0)),
            float(span.get("bbox", (0.0,))[0]),
        )
        for span in spans
        if span.get("text", "").strip()
    )


__all__ = [
    "SequenceItem",
    "SequenceLine",
    "dominant_font",
    "find_heading_sequences",
    "mostly_bold",
    "sequence_items",
    "sequence_numbering",
    "x_bucket",
]
