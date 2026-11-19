"""Font inspection, ToUnicode CMap detection, Type 3 font diagnostics, and name normalization."""

from __future__ import annotations

import re
from typing import Any

# TeX bold fonts (cmbx, cmb, cmssbx, msbm, eufb, wncyb, ...): PyMuPDF
# reports flags=0/20 without TEXT_FONT_BOLD and names carry no 'bold'
# substring, but weight is encoded as 'b' after the foundry prefix
# (cmr vs cmb/cmbx, msam vs msbm, eufm vs eufb) with a trailing design
# size. Scoped to known TeX prefixes so names like Cambria never match.
_TEX_BOLD_FONT_RE = re.compile(
    r"^(cm|ms|euf|eus|wncy|lasy|stmary|rsfs)([a-z]*?b[a-z]*?)\d*$",
    re.IGNORECASE,
)


def normalize_font_name(font: str) -> str:
    """Return canonical normalized font name (lowercase, no leading slash or subset prefix).

    Args:
        font: Raw font name string from a PDF span or font descriptor.

    Returns:
        str: Lowercased font stem stripped of leading '/' and 'XXXXXX+' subset prefixes.
    """
    if not font:
        return ""
    clean = font.lstrip("/")
    if "+" in clean:
        clean = clean.split("+")[-1]
    return clean.lower()


def is_tex_bold_font(font_name: str) -> bool:
    """Return True if a font name marks TeX bold (cmbx10, msbm10, eufb10, ...)."""
    stem = normalize_font_name(font_name)
    return bool(_TEX_BOLD_FONT_RE.match(stem))


def is_font_in_to_unicode_set(
    font: str, fonts_with_to_unicode: set[str] | None
) -> bool:
    """Return whether a font name is present in a set of fonts with /ToUnicode.

    Handles case-insensitivity, leading slashes, and subset prefixes (e.g. 'BAAAAA+CMMI10').

    Args:
        font: Font name string from span or PDF font descriptor.
        fonts_with_to_unicode: Set of font name strings known to have valid /ToUnicode CMaps.

    Returns:
        bool: True if the font matches an entry in fonts_with_to_unicode; False otherwise.
    """
    if not font or not fonts_with_to_unicode:
        return False
    norm = normalize_font_name(font)
    if not norm:
        return False
    if font in fonts_with_to_unicode or norm in fonts_with_to_unicode:
        return True
    return any(normalize_font_name(ufont) == norm for ufont in fonts_with_to_unicode)


def font_has_to_unicode(document: Any, xref: int) -> bool:
    """Return whether a PDF font dictionary has a usable ToUnicode entry.

    Args:
        document: PyMuPDF Document or fitz-compatible object providing
            `xref_get_key`.
        xref: PDF object xref ID for the font dictionary.

    Returns:
        bool: True if the font contains a non-null, usable /ToUnicode mapping,
            False otherwise.
    """
    try:
        key_type, key_value = document.xref_get_key(xref, "ToUnicode")
        return key_type != "null" and key_value not in ("", "null")
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return False


def page_type3_font_diagnostics(page: Any, document: Any) -> list[dict[str, Any]]:
    """Return local diagnostics for Type3 fonts used by one PyMuPDF page.

    Args:
        page: PyMuPDF Page object to inspect for embedded fonts.
        document: PyMuPDF Document object containing the page and font xrefs.

    Returns:
        list[dict[str, Any]]: List of diagnostic dictionaries for each Type 3
            font found, containing 'xref', 'name', 'encoding', and
            'has_to_unicode' status. Empty when the font scan is unavailable,
            so already-extracted text is kept rather than dropped.
    """
    try:
        diagnostics = []
        for font in page.get_fonts(full=True):
            if len(font) <= 2 or "type3" not in str(font[2]).lower():
                continue
            xref = int(font[0])
            diagnostics.append(
                {
                    "xref": xref,
                    "name": str(font[3]) if len(font) > 3 and font[3] else "unnamed",
                    "encoding": str(font[5]) if len(font) > 5 and font[5] else "",
                    "has_to_unicode": font_has_to_unicode(document, xref),
                }
            )
        return diagnostics
    except Exception:  # noqa: BLE001 - font scan is advisory; contain any backend failure
        return []


def page_uses_unsafe_type3_fonts(page: Any, document: Any) -> bool:
    """Return whether a page contains unmapped Type 3 fonts requiring local OCR fallback.

    Args:
        page: PyMuPDF Page object to inspect for fonts.
        document: PyMuPDF Document object containing the page and font xrefs.

    Returns:
        bool: True if the page contains unmapped Type 3 fonts lacking a usable
            ToUnicode mapping, False otherwise.
    """
    return any(
        not font["has_to_unicode"]
        for font in page_type3_font_diagnostics(page, document)
    )


def get_fonts_with_to_unicode(page: Any, document: Any) -> set[str]:
    """Determine which fonts on a page have a valid /ToUnicode CMap.

    Inspects embedded fonts referenced on a page and queries their object xrefs
    for non-null /ToUnicode dictionaries or streams.

    Args:
        page: PyMuPDF Page or compatible object providing `get_fonts(full=True)`.
        document: PyMuPDF Document or compatible object providing `xref_get_key`.

    Returns:
        set[str]: Set of font names (original, lowercased, and without subset prefixes)
            that possess a valid ToUnicode mapping.
    """
    fonts_with_to_unicode: set[str] = set()
    if page is None or document is None:
        return fonts_with_to_unicode

    try:
        font_list = page.get_fonts(full=True)
    except Exception:
        return fonts_with_to_unicode

    for font_info in font_list:
        try:
            if isinstance(font_info, dict):
                xref = int(font_info.get("xref", 0))
                has_to_u = font_info.get("has_to_unicode")
                if has_to_u is None:
                    has_to_u = font_has_to_unicode(document, xref)
                if not has_to_u:
                    continue
                names = [font_info.get("name"), font_info.get("basefont")]
            else:
                xref = int(font_info[0])
                if not font_has_to_unicode(document, xref):
                    continue
                names = [
                    font_info[3] if len(font_info) > 3 else None,
                    font_info[4] if len(font_info) > 4 else None,
                ]

            for name in names:
                if not name:
                    continue
                name_str = str(name)
                clean = name_str.lstrip("/")
                norm = normalize_font_name(name_str)
                fonts_with_to_unicode.update(
                    {name_str, name_str.lower(), clean, clean.lower(), norm}
                )
                if "+" in clean:
                    unprefixed = clean.split("+", 1)[1]
                    fonts_with_to_unicode.add(unprefixed)
        except (IndexError, TypeError, ValueError):
            continue

    return fonts_with_to_unicode


__all__ = [
    "_TEX_BOLD_FONT_RE",
    "is_tex_bold_font",
    "font_has_to_unicode",
    "get_fonts_with_to_unicode",
    "is_font_in_to_unicode_set",
    "normalize_font_name",
    "page_type3_font_diagnostics",
    "page_uses_unsafe_type3_fonts",
]
