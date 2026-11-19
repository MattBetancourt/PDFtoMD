"""Heading veto: reject candidate heading text that reads as prose or structure."""

from __future__ import annotations

import re

_CAPTION_PATTERN = re.compile(r"^(Figure|Fig\.|Table)\s+\d+", re.IGNORECASE)
# A section marker must carry a title; bare enumerations and bullets are
# vetoed here, while neighboring entries distinguish titles from lists.
_LIST_ITEM_PATTERN = re.compile(r"^([•\-\*+]|(?:\d+|[A-Z]|[IVXLCDM]+)[.)]\s*$)")
_TOC_PATTERN = re.compile(r"(\.{2,}|\s{3,})\d+\s*$|(\.\s*){3,}\d*$")
_SECTION_START_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*[.)]?|[A-Z](?:\.\d+)*[.)]?|[IVXLCDM]+[.)]?)"
    r"\s+(?=[A-Z][a-zA-Z])"
)
_MATH_FRAGMENT_PATTERN = re.compile(r"[=<>≤≥∑∏∫±×]|\$|\\[a-zA-Z]+")
# Short capitalised headings may end in '.' (title-cased display headings
# such as "Humanity's Home Base.") or ':' (labels such as "Changing objectives:")
# once typography has made them heading candidates. Longer runs are
# sentences or run-in lead-ins; ';' always marks a clause.
_PERIOD_HEADING_MAX_WORDS = 8
_COLON_HEADING_MAX_WORDS = 6


def _is_all_caps_title(text: str) -> bool:
    """Return True when text is an ALL-CAPS title (e.g. 'CHAPTER 1.').

    Requires at least one cased character and no lowercase cased
    characters. Used as a text-shape proxy for gate-passing lines in
    the terminal-punctuation veto exemption.
    """
    cased = [c for c in text if c.isupper() or c.islower()]
    return bool(cased) and text == text.upper()


def _is_title_cased(words: list[str]) -> bool:
    """Return True when most words of four or more letters are capitalised.

    Short function words ('and', 'to', 'of') are ignored; style guides
    disagree on longer prepositions ('from', 'with'), so a majority rather
    than every word is required.
    """
    content = [w for w in words if sum(c.isalpha() for c in w) >= 4]
    capitalised = sum(
        next((c for c in w if c.isalpha()), "").isupper() for w in content
    )
    return 2 * capitalised > len(content) if content else True


def _is_punctuated_label(stripped: str, words: list[str]) -> bool:
    """Return True for a short capitalised heading ending in '.' or ':'.

    Display headings end in a period but are title-cased ("Humanity's Home
    Base."); a sentence-case line ending in a period is a sentence. Labels
    end in a colon ("Changing objectives:"). Lowercase fragments, longer
    sentences, run-in lead-ins and ';' clauses do not qualify.
    """
    first_alpha = next((c for c in stripped if c.isalpha()), "")
    if not first_alpha.isupper():
        return False
    if stripped.endswith("."):
        return len(words) <= _PERIOD_HEADING_MAX_WORDS and _is_title_cased(words)
    if stripped.endswith(":"):
        return len(words) <= _COLON_HEADING_MAX_WORDS
    return False


def is_diagram_caption(text: str) -> bool:
    """Recognize the selected exact pdf-inspector caption prefix after trim."""
    return text.strip().startswith("Diagram ")


def is_vetoed_heading(text: str, *, typography_gated: bool = False) -> bool:
    """Apply the veto and exclusion battery to candidate headings (Stage 4).

    Strictly vetoes a candidate heading line and forces it to prose if:
    - List items or bullet points ('•', '-', '*', '1.').
    - Table of Contents entries (dot leaders or trailing page number folios).
    - Figure / Table captions (regex: ^(Figure|Fig\\.|Table)\\s+\\d+).
    - Exact case-sensitive ``Diagram `` captions, with or without a reference.
    - Table rows or code blocks.
    - Lines ending with terminal punctuation ('.', ':', ';').
    - Lines with length > 15 words or > 120 characters.

    Text alone cannot tell a short punctuated heading from a sentence, so
    the punctuation veto always applies to bare text. Callers set
    ``typography_gated`` only where a heading still requires a tier match
    and the body-tier gate; short capitalised '.'/':' headings are then
    exempt (see ``_is_punctuated_label``).

    Args:
        text: Candidate heading text string.
        typography_gated: True when the caller emits a heading only after
            typographic evidence (heading tier and body-tier gate) passes.

    Returns:
        bool: True if line is vetoed (forced to prose); False otherwise.
    """
    stripped = text.strip()
    if not stripped:
        return True

    if _MATH_FRAGMENT_PATTERN.search(stripped):
        return True

    # 1. Length veto: > 15 words or > 120 characters
    words = stripped.split()
    if len(words) > 15 or len(stripped) > 120:
        return True

    # 2. Terminal punctuation veto: ends with '.', ':', ';'
    # Exempt gate-passing shapes: numbered section titles ('1. Intro.')
    # and ALL-CAPS titles ('CHAPTER 1.'). Other vetoes (length,
    # caption, list, TOC) still apply — e.g. bare '1.' stays vetoed
    # via the list pattern below. Typography-gated callers also exempt
    # short capitalised '.'/':' headings.
    if stripped.endswith((".", ":", ";")):
        if not (
            _SECTION_START_RE.match(stripped)
            or _is_all_caps_title(stripped)
            or (typography_gated and _is_punctuated_label(stripped, words))
        ):
            return True

    # 3. Figure / Table captions veto: regex ^(Figure|Fig\.|Table)\s+\d+
    # pdf-inspector classify.rs L8-L29: Diagram is an unconditional prefix.
    if _CAPTION_PATTERN.match(stripped) or is_diagram_caption(stripped):
        return True

    # 4. List items or bullet points ('•', '-', '*', '1.')
    if _LIST_ITEM_PATTERN.match(stripped):
        return True

    # 5. Table rows or code blocks
    if stripped.startswith("|") or stripped.count("|") >= 2:
        return True
    if stripped.startswith("```") or stripped.endswith("```"):
        return True

    # 6. Table of Contents entries (dot leaders or trailing page number folios)
    if _TOC_PATTERN.search(stripped):
        return True

    return False


__all__ = ["is_diagram_caption", "is_vetoed_heading"]
