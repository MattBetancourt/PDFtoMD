"""Rendered-glyph evidence: corroborated math letter styles and unresolved glyphs.

MuPDF's text device reports, for each glyph it draws, the actual font, input
code, glyph ID and decoded Unicode; structured text keeps only the Unicode.
This adapter copies that evidence into Python values for page decisions:

- CMSY/MSBM letters keep their script/double-struck style only when the
  embedded program's name, the glyph name and a null ToUnicode corroborate it.
- CMMI oldstyle figures (AGL U+F730..U+F739) read as ASCII digits only when
  both the PDF font name and the embedded program's own name are CMMI, the
  drawn glyph's name is an oldstyle figure, the font's ToUnicode has no entry
  for the code, and no ActualText or ToUnicode continuation on the page emits
  the same value (their characters can share the glyph's origin).
- Windows symbol-font producers write the private-use value U+F000 + code into
  /ToUnicode. Such a value reads as the drawn glyph's Adobe Glyph List text
  only when the resource is the unembedded standard 14 Type1 /Symbol under its
  built-in encoding, its ToUnicode entry for the code is exactly U+F000 + code,
  the AGL text is not itself private use, and the same ActualText and
  continuation value guard as the oldstyle figures passes.
- A glyph is unresolved when its decoded value is not text: a control, a
  surrogate, or a U+FFFD that its font does not author. Authoring takes both
  a ToUnicode entry of exactly U+FFFD and a glyph name that resolves to U+FFFD
  under the Adobe Glyph List rules. Other U+FFFD values remain unresolved
  unless their glyph identity supports recovery.
- Unresolved single glyphs can recover their actual glyph name's AGL text,
  when every associated resource agrees that no usable mapping contradicts it.

Glyphs inside /ActualText marked content take no part in these decisions: the
author's replacement text (MuPDF drops the glyphs when it is empty) stands for
them. Their full replacement extent is unavailable, as are shifted character
origins in ToUnicode continuations. Any ActualText glyph or suspect continuation
therefore disables glyph-name fallback for its page. Duplicate reports of one
glyph (fill plus clip) share a key.

The per-character functions ``find_glyph_evidence``, ``restyle_characters`` and
``unresolved_block_count`` have two callers. ``page_geometry`` reads the evidence
with styling on and applies the replacements to its characters.
``count_unresolved_glyph_blocks`` (used by ``metadata``) reads it with styling off
and repeats the same join without changing its input, so both count the same
unresolved glyphs.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from pdfminer.glyphlist import glyphname2unicode

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

logger = logging.getLogger(__name__)

_LATIN_CAPITALS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_SCRIPT_CAPITALS = "𝒜ℬ𝒞𝒟ℰℱ𝒢ℋℐ𝒥𝒦ℒℳ𝒩𝒪𝒫𝒬ℛ𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵"
_BLACKBOARD_CAPITALS = "𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ"
_LETTER_STYLES = {
    "cmsy": dict(zip(_LATIN_CAPITALS, _SCRIPT_CAPITALS, strict=True)),
    "msbm": dict(zip(_LATIN_CAPITALS, _BLACKBOARD_CAPITALS, strict=True)),
}
# An optional six-capital subset tag, then a styled family and design size.
_LETTER_FAMILY = re.compile(r"(?:[A-Z]{6}\+)?((?i:cmsy|msbm|cmmi))[0-9]+")
_OLDSTYLE_DIGITS = {
    f"{name}oldstyle": str(digit)
    for digit, name in enumerate(
        ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    )
}
# MuPDF decodes the oldstyle names to these values; only they need CMMI evidence.
_OLDSTYLE_VALUES = re.compile("[\uf730-\uf739]")
_OLDSTYLE_FIGURES = "".join(chr(value) for value in range(0xF730, 0xF73A))
# Windows symbol fonts (cmap platform 3, encoding 0) place code c at U+F000 + c.
_SYMBOL_PRIVATE_USE_BASE = 0xF000
_SYMBOL_PRIVATE_USE_VALUES = re.compile("[\uf000-\uf0ff]")
_SYMBOL_PRIVATE_USE = "".join(chr(value) for value in range(0xF000, 0xF100))
# Unreadable ActualText may emit any value these normalizations replace.
_NORMALIZED_VALUES = _OLDSTYLE_FIGURES + _SYMBOL_PRIVATE_USE
_REPLACEMENT_CHARACTER = 0xFFFD
_AGL_BMP_NAME = re.compile(r"uni(?:[0-9A-F]{4})+")
_AGL_SCALAR_NAME = re.compile(r"u[0-9A-F]{4,6}")

# A character origin rounded to 0.001pt; a glyph key adds its code point.
OriginKey = tuple[float, float]
GlyphKey = tuple[float, float, int]
# One candidate font for a glyph: its ToUnicode CMap and the glyph's name.
_Candidate = tuple[Any, str | None]


@dataclass(frozen=True)
class _Glyph:
    unicode: int
    cid: int
    font_pointer: int
    type3: bool
    font_name: str
    glyph_name: str
    origin: tuple[float, float]
    actual_text: bool
    # Further code points of the same ToUnicode mapping (MuPDF continuations).
    sequence: tuple[int, ...] = ()


@dataclass(frozen=True)
class _FontResource:
    descriptor: Any
    letter_family: str | None
    # The unembedded standard 14 Type1 /Symbol under its built-in encoding.
    standard_symbol: bool = False


@dataclass(frozen=True)
class _GlyphEvidence:
    replacements: dict[GlyphKey, str]
    unresolved: frozenset[OriginKey]
    recoveries: frozenset[GlyphKey] = frozenset()


@dataclass(frozen=True, slots=True)
class GlyphFindings:
    """A page's rendered-glyph evidence, before structured text joins it.

    ``suspect_blocks`` counts source blocks showing a non-text character.
    ``complete`` is False when the device pass failed; the unresolved count then
    fails closed to ``suspect_blocks``. ``recoveries`` are the replacement keys
    that recover an unresolved glyph's name; one that no character joins stays
    unresolved.
    """

    suspect_blocks: int
    complete: bool
    replacements: Mapping[GlyphKey, str]
    unresolved: frozenset[OriginKey]
    recoveries: frozenset[GlyphKey]

    @property
    def found(self) -> bool:
        """Whether a complete pass found a replacement or an unresolved glyph."""
        return self.complete and bool(self.replacements or self.unresolved)


def _is_text_scalar(value: int) -> bool:
    """Apply MuPDF's ToUnicode validity rule: 8-13 are whitespace, other controls are bad."""
    if 8 <= value <= 13:
        return True
    return (
        0x20 <= value <= 0x10FFFF
        and not 0x7F <= value <= 0x9F
        and not 0xD800 <= value <= 0xDFFF
    )


def _is_private_use(value: int) -> bool:
    """Whether a code point lies in a Unicode private-use area."""
    return (
        0xE000 <= value <= 0xF8FF
        or 0xF0000 <= value <= 0xFFFFD
        or 0x100000 <= value <= 0x10FFFD
    )


def _is_suspect_character(character: str) -> bool:
    """Whether structured text may hold an unresolved glyph here."""
    value = ord(character)
    return value == _REPLACEMENT_CHARACTER or not _is_text_scalar(value)


def _agl_component_text(component: str) -> str:
    """Map one AGL component; unknown or invalid names contribute no text."""
    if component in glyphname2unicode:
        return glyphname2unicode[component]
    if _AGL_BMP_NAME.fullmatch(component):
        values = [int(component[i : i + 4], 16) for i in range(3, len(component), 4)]
    elif _AGL_SCALAR_NAME.fullmatch(component):
        values = [int(component[1:], 16)]
    else:
        return ""
    if any(value > 0x10FFFF or 0xD800 <= value <= 0xDFFF for value in values):
        return ""
    return "".join(chr(value) for value in values)


def _glyph_name_text(glyph_name: str | None) -> str:
    """Resolve the full AGL name: suffix removal, components, then concatenation."""
    if not glyph_name:
        return ""
    components = glyph_name.split(".", 1)[0].split("_")
    return "".join(_agl_component_text(part) for part in components)


def _names_replacement_character(glyph_name: str | None) -> bool:
    """Compare the complete AGL result to exactly U+FFFD, including components."""
    return _glyph_name_text(glyph_name) == "\ufffd"


def _origin_key(x: float, y: float) -> OriginKey:
    return (round(x, 3), round(y, 3))


def _letter_family(name: str | None) -> str | None:
    match = _LETTER_FAMILY.fullmatch(name) if name else None
    return match[1].lower() if match else None


def _cff_font_name(data: bytes) -> str | None:
    """Read a single-font CFF program's Name INDEX; malformed data yields None."""
    # Header: major version, minor version, header size, absolute offset size.
    if len(data) < 4 or data[0] != 1 or data[2] < 4:
        return None
    start = data[2]
    if len(data) < start + 3:
        return None
    count = int.from_bytes(data[start : start + 2], "big")
    size = data[start + 2]
    # A PDF FontFile3 Type1C program holds exactly one font.
    if count != 1 or not 1 <= size <= 4:
        return None
    offsets = start + 3
    if len(data) < offsets + 2 * size:
        return None
    first = int.from_bytes(data[offsets : offsets + size], "big")
    last = int.from_bytes(data[offsets + size : offsets + 2 * size], "big")
    # INDEX offsets count from 1, relative to the byte before the entry data.
    base = offsets + 2 * size - 1
    if first != 1 or last <= first or len(data) < base + last:
        return None
    return data[base + first : base + last].decode("ascii", "replace")


def _opentype_cff_table(data: bytes) -> bytes | None:
    if len(data) < 12 or data[:4] != b"OTTO":
        return None
    table_count = int.from_bytes(data[4:6], "big")
    if len(data) < 12 + 16 * table_count:
        return None
    for index in range(table_count):
        record = data[12 + 16 * index : 28 + 16 * index]
        if record[:4] == b"CFF ":
            offset = int.from_bytes(record[8:12], "big")
            length = int.from_bytes(record[12:16], "big")
            return (
                data[offset : offset + length] if offset + length <= len(data) else None
            )
    return None


def _program_font_name(extension: str, program: bytes) -> str | None:
    """Return the embedded font program's own PostScript name, if readable."""
    if extension in ("pfa", "pfb"):
        # Only the unencrypted header before eexec is read.
        header = program.split(b"eexec", 1)[0]
        name = re.search(rb"/FontName\s+/([^\s]+)\s+def", header)
        return name[1].decode("ascii", "replace") if name else None
    if extension == "cff":
        return _cff_font_name(program)
    if extension == "otf":
        table = _opentype_cff_table(program)
        return _cff_font_name(table) if table is not None else None
    return None


def _rendered_glyphs(
    page: Any, mupdf: Any, *, glyph_names: bool
) -> tuple[list[_Glyph], str] | None:
    """Copy rendered glyphs and page ActualText, or None after a callback failure."""

    class GlyphDevice(mupdf.FzDevice2):
        def __init__(self) -> None:
            super().__init__()
            self.use_virtual_fill_text()
            self.use_virtual_stroke_text()
            self.use_virtual_clip_text()
            self.use_virtual_clip_stroke_text()
            self.use_virtual_ignore_text()
            self.use_virtual_begin_metatext()
            self.use_virtual_end_metatext()
            self.glyphs: list[_Glyph] = []
            self.metatext: list[int] = []
            self.actual_text: list[str] = []
            self.failure: Exception | None = None

        def collect(self, text: Any, ctm: Any) -> None:
            # SWIG prints and swallows director-callback exceptions, which
            # would leave partial evidence; record the failure instead.
            if self.failure is not None:
                return
            try:
                actual_text = mupdf.FZ_METATEXT_ACTUALTEXT in self.metatext
                first = len(self.glyphs)
                raw_span = text.head
                while raw_span:
                    span = mupdf.FzTextSpan(raw_span)
                    font = span.font()
                    font_pointer = font.m_internal_value()
                    type3 = font.fz_font_t3_procs() is not None
                    font_name = font.fz_font_name()
                    for index in range(raw_span.len):
                        item = span.items(index)
                        if item.cid < 0 and item.gid < 0:
                            # A one-to-many mapping continues the previous glyph.
                            if len(self.glyphs) > first:
                                glyph = self.glyphs[-1]
                                self.glyphs[-1] = replace(
                                    glyph, sequence=(*glyph.sequence, item.ucs)
                                )
                            continue
                        point = mupdf.fz_transform_point(
                            mupdf.FzPoint(item.x, item.y), mupdf.FzMatrix(ctm)
                        )
                        self.glyphs.append(
                            _Glyph(
                                unicode=item.ucs,
                                cid=item.cid,
                                font_pointer=font_pointer,
                                type3=type3,
                                font_name=font_name,
                                # A U+FFFD needs its name to show authorship.
                                # Type3 glyph IDs have no name in the font.
                                glyph_name=(
                                    font.fz_get_glyph_name2(item.gid)
                                    if item.gid >= 0
                                    and not type3
                                    and (
                                        glyph_names
                                        or item.ucs == _REPLACEMENT_CHARACTER
                                    )
                                    else ""
                                ),
                                origin=(point.x, point.y),
                                actual_text=actual_text,
                            )
                        )
                    raw_span = raw_span.next
            except Exception as error:
                self.failure = error

        def fill_text(
            self,
            ctx: Any,
            text: Any,
            ctm: Any,
            colorspace: Any,
            color: Any,
            alpha: Any,
            colorparams: Any,
        ) -> None:
            self.collect(text, ctm)

        def stroke_text(
            self,
            ctx: Any,
            text: Any,
            stroke: Any,
            ctm: Any,
            colorspace: Any,
            color: Any,
            alpha: Any,
            colorparams: Any,
        ) -> None:
            self.collect(text, ctm)

        # Render mode 7 reaches only the clip callbacks; modes 4-6 also fill
        # or stroke the same glyphs, which then share an evidence key.
        def clip_text(self, ctx: Any, text: Any, ctm: Any, scissor: Any) -> None:
            self.collect(text, ctm)

        def clip_stroke_text(
            self, ctx: Any, text: Any, stroke: Any, ctm: Any, scissor: Any
        ) -> None:
            self.collect(text, ctm)

        def ignore_text(self, ctx: Any, text: Any, ctm: Any) -> None:
            self.collect(text, ctm)

        def begin_metatext(self, ctx: Any, meta: int, text: Any) -> None:
            try:
                self.metatext.append(int(meta))
                if int(meta) == mupdf.FZ_METATEXT_ACTUALTEXT:
                    # Unreadable text may hold any value; assume it holds them all.
                    self.actual_text.append(
                        text if isinstance(text, str) else _NORMALIZED_VALUES
                    )
            except Exception as error:
                self.failure = self.failure or error

        def end_metatext(self, ctx: Any) -> None:
            # MuPDF tolerates a mismatched pop; so does this observer.
            if self.metatext:
                self.metatext.pop()

    # Structured-text origins are unrotated page coordinates, so derotate the
    # device pass for /Rotate pages to share their keys.
    derotation = mupdf.FzMatrix(*page.derotation_matrix)
    device = GlyphDevice()
    try:
        mupdf.fz_run_page(page.this, device, derotation, mupdf.FzCookie())
    finally:
        mupdf.fz_close_device(device)
    if device.failure is not None:
        logger.warning(
            "Unable to inspect rendered glyphs: text device failed",
            exc_info=device.failure,
        )
        return None
    return device.glyphs, "".join(device.actual_text)


def _type3_unicode_map(pdf: Any, document: Any, xref: int, mupdf: Any) -> Any:
    """Load a Type3 font's own ToUnicode CMap, or None; the caller drops it.

    The font itself is never loaded here: its glyph procedures need the
    resource stack of the content that uses it.
    """
    kind, value = document.xref_get_key(xref, "ToUnicode")
    if kind != "xref":
        return None
    reference = pdf.pdf_new_indirect(int(value.split()[0]), 0)
    if not reference.pdf_is_stream():
        return None
    return mupdf.ll_pdf_load_embedded_cmap(pdf.m_internal, reference.m_internal)


def _type3_glyph_names(pdf: Any, xref: int, mupdf: Any) -> dict[int, str]:
    """Read a Type3 font's code-to-name /Differences without loading the font."""
    font = mupdf.pdf_load_object(pdf, xref)
    differences = font.pdf_dict_gets("Encoding").pdf_dict_gets("Differences")
    names: dict[int, str] = {}
    code = 0
    for index in range(differences.pdf_array_len()):
        item = differences.pdf_array_get(index)
        if item.pdf_is_int():
            code = item.pdf_to_int()
        elif item.pdf_is_name():
            names[code] = item.pdf_to_name()
            code += 1
    return names


def _authors_replacement_character(
    glyph: _Glyph, candidates: list[_Candidate], mupdf: Any
) -> bool:
    """Whether every candidate font authors this glyph as exactly U+FFFD.

    Its ToUnicode must map the code to U+FFFD and the glyph's own name must
    resolve to U+FFFD; an unavailable name does not. The scalar lookup returns
    -1 for both an absent entry and a multi-code-point one, so it never proves
    absence; the native continuation items do that.
    """
    return (
        bool(candidates)
        and glyph.cid >= 0
        and all(
            unicode_map is not None
            and mupdf.ll_pdf_lookup_cmap(unicode_map, glyph.cid)
            == _REPLACEMENT_CHARACTER
            and _names_replacement_character(glyph_name)
            for unicode_map, glyph_name in candidates
        )
    )


def _is_unresolved(glyph: _Glyph, candidates: list[_Candidate], mupdf: Any) -> bool:
    if glyph.actual_text:
        return False
    if not all(_is_text_scalar(value) for value in glyph.sequence):
        return True
    if glyph.unicode != _REPLACEMENT_CHARACTER:
        return not _is_text_scalar(glyph.unicode)
    if glyph.sequence:
        # One authored mapping whose first code point is U+FFFD.
        return False
    return not _authors_replacement_character(glyph, candidates, mupdf)


def _fallback_text(
    glyph: _Glyph, candidates: list[_Candidate], mupdf: Any
) -> str | None:
    """Recover an unresolved single glyph only with resource/name agreement.

    Scalar -1 can mean an authored sequence, so native continuations remain
    authoritative. Type3 names cannot be associated with the actual resource
    through these descriptors; their existing warning policy stands.
    """
    if glyph.type3 or glyph.sequence or glyph.cid < 0 or not candidates:
        return None
    values: set[str] = set()
    for unicode_map, glyph_name in candidates:
        mapped = (
            mupdf.ll_pdf_lookup_cmap(unicode_map, glyph.cid)
            if unicode_map is not None
            else -1
        )
        if _is_text_scalar(mapped) and mapped != _REPLACEMENT_CHARACTER:
            return None
        text = _glyph_name_text(glyph_name)
        if not text or any(_is_suspect_character(char) for char in text):
            return None
        values.add(text)
    return next(iter(values)) if len(values) == 1 else None


def _oldstyle_digit(glyph: _Glyph, unicode_map: Any, mupdf: Any) -> str | None:
    """Return the ASCII digit a CMMI oldstyle figure draws, absent an explicit entry.

    The drawn glyph's own name must be an oldstyle figure whose AGL value
    MuPDF decoded. Scalar -1 without a continuation means the ToUnicode map
    has no entry for the code; any present entry, even the same PUA value, wins.
    """
    digit = _OLDSTYLE_DIGITS.get(glyph.glyph_name)
    if (
        digit is None
        or glyph.sequence
        or glyph.cid < 0
        or chr(glyph.unicode) != _glyph_name_text(glyph.glyph_name)
    ):
        return None
    if (
        unicode_map is not None
        and mupdf.ll_pdf_lookup_cmap(unicode_map, glyph.cid) != -1
    ):
        return None
    return digit


def _symbol_text(glyph: _Glyph, unicode_map: Any, mupdf: Any) -> str | None:
    """Return the AGL text of a standard Symbol glyph reported at U+F000 + code.

    The font's ToUnicode entry for the code must be exactly that private-use
    value, so any other present entry, including a usable explicit mapping or
    other private-use text, wins. The drawn glyph's own name supplies the text;
    names whose AGL value is itself private use, or that are unknown, keep the
    reported value.
    """
    private_use = _SYMBOL_PRIVATE_USE_BASE + glyph.cid
    if (
        glyph.sequence
        or not 0 <= glyph.cid <= 0xFF
        or glyph.unicode != private_use
        or unicode_map is None
        or mupdf.ll_pdf_lookup_cmap(unicode_map, glyph.cid) != private_use
    ):
        return None
    text = _glyph_name_text(glyph.glyph_name)
    if not text or any(
        _is_suspect_character(character) or _is_private_use(ord(character))
        for character in text
    ):
        return None
    return text


def _is_standard_symbol(document: Any, xref: int, descriptor: Any) -> bool:
    """Whether a font resource is the unembedded standard 14 Symbol font.

    PDF 32000-1 defines /BaseFont /Symbol, unembedded, as the standard font
    whose built-in encoding (Annex D.5) applies when the dictionary has no
    /Encoding. Aliases MuPDF also maps to its Symbol face (SymbolMT, TrueType
    subtypes, style suffixes) and subset-tagged names are not that font.

    Only direct name values qualify: an indirect /Subtype or /BaseFont object
    is not read, and an indirect /Encoding object counts as present, so those
    resources keep their reported values. A direct /Encoding null counts as
    absent. A font dictionary written directly in /Resources has no xref of
    its own (PyMuPDF reports 0) and is likewise never treated as Symbol.

    Embedding is judged from keys alone, never by reading the program: any
    non-null /FontFile, /FontFile2 or /FontFile3 entry, even one that is not a
    stream and that MuPDF ignores, disqualifies the resource.
    """
    return (
        xref > 0
        and document.xref_get_key(xref, "Subtype") == ("name", "/Type1")
        and document.xref_get_key(xref, "BaseFont") == ("name", "/Symbol")
        and document.xref_get_key(xref, "Encoding")[0] == "null"
        and not descriptor.is_embedded
        and all(
            document.xref_get_key(xref, f"FontDescriptor/{key}")[0] == "null"
            for key in ("FontFile", "FontFile2", "FontFile3")
        )
    )


def _letter_replacements(
    glyphs: list[_Glyph],
    resource_pointers: dict[int, list[_FontResource]],
    mupdf: Any,
    *,
    shifted_values: frozenset[int],
) -> dict[tuple[float, float, int], str]:
    candidates: dict[tuple[float, float, int], set[str]] = {}
    for glyph in glyphs:
        if not 0 <= glyph.unicode <= 0x10FFFF:
            continue
        original = chr(glyph.unicode)
        replacement = original
        family = _letter_family(glyph.font_name)
        resources = resource_pointers.get(glyph.font_pointer, [])
        if (
            family
            and not glyph.actual_text
            and len(resources) == 1
            and resources[0].letter_family == family
        ):
            cmap = resources[0].descriptor.to_unicode
            if family == "cmmi":
                # An authored character with this value may share the key.
                if glyph.unicode not in shifted_values:
                    replacement = _oldstyle_digit(glyph, cmap, mupdf) or original
            # A present map may contain multi-codepoint sequences. Phase 1
            # preserves every entry rather than interpreting a scalar lookup.
            elif glyph.glyph_name == original and not cmap:
                replacement = _LETTER_STYLES[family].get(glyph.glyph_name, original)
        elif (
            not glyph.actual_text
            and len(resources) == 1
            and resources[0].standard_symbol
            # An authored character with this value may share the key.
            and glyph.unicode not in shifted_values
        ):
            cmap = resources[0].descriptor.to_unicode
            replacement = _symbol_text(glyph, cmap, mupdf) or original
        key = (*_origin_key(*glyph.origin), glyph.unicode)
        candidates.setdefault(key, set()).add(replacement)
    return {
        key: next(iter(values))
        for key, values in candidates.items()
        if len(values) == 1 and next(iter(values)) != chr(key[2])
    }


def _glyph_evidence(
    page: Any,
    document: Any,
    records: list[Any],
    mupdf: Any,
    *,
    style_families: frozenset[str],
    symbol_private_use: bool,
    suspect: bool,
) -> _GlyphEvidence | None:
    """Return letter replacements and unresolved glyph origins, or None on failure."""
    pdf = mupdf.PdfDocument(document.this)
    descriptors: dict[int, Any] = {}
    type3_maps: dict[int, Any] = {}
    type3_names: dict[int, dict[int, str]] = {}
    try:
        for record in records:
            xref = record[0]
            if record[2] == "Type3":
                if suspect and xref not in type3_maps:
                    type3_maps[xref] = _type3_unicode_map(pdf, document, xref, mupdf)
                    type3_names[xref] = _type3_glyph_names(pdf, xref, mupdf)
                continue
            if xref in descriptors:
                continue
            reference = pdf.pdf_new_indirect(xref, 0)
            descriptor = mupdf.ll_pdf_load_font(
                pdf.m_internal, mupdf.PdfObj().m_internal, reference.m_internal
            )
            descriptors[xref] = descriptor

        resource_pointers: dict[int, list[_FontResource]] = {}
        for xref, descriptor in descriptors.items():
            family = None
            if style_families:
                _, extension, subtype, program = document.extract_font(xref)
                if subtype == "Type1" and program:
                    # PDF /BaseFont names can rename an unrelated embedded face.
                    # Corroborate with the embedded program's own font name.
                    family = _letter_family(_program_font_name(extension, program))
            standard_symbol = symbol_private_use and _is_standard_symbol(
                document, xref, descriptor
            )
            resource_pointers.setdefault(int(descriptor.font.this), []).append(
                _FontResource(
                    descriptor=descriptor,
                    letter_family=family if family in style_families else None,
                    standard_symbol=standard_symbol,
                )
            )
        # CMMI digits check each code's own ToUnicode entry, so any map may need it.
        # Symbol private-use values come from a present ToUnicode map.
        style = any(
            resource.letter_family == "cmmi"
            or resource.standard_symbol
            or (resource.letter_family and not resource.descriptor.to_unicode)
            for resources in resource_pointers.values()
            for resource in resources
        )
        if not style and not suspect:
            return _GlyphEvidence(replacements={}, unresolved=frozenset())

        rendering = _rendered_glyphs(page, mupdf, glyph_names=style or suspect)
        if rendering is None:
            return None
        glyphs, actual_text = rendering
        # Values emitted at untracked origins: ActualText and continuations.
        shifted_values = frozenset(map(ord, actual_text)) | frozenset(
            value for glyph in glyphs for value in glyph.sequence
        )
        has_untracked_extent = any(
            glyph.actual_text
            or any(
                value == _REPLACEMENT_CHARACTER or not _is_text_scalar(value)
                for value in glyph.sequence
            )
            for glyph in glyphs
        )
        unresolved: set[GlyphKey] = set()
        fallback_candidates: dict[GlyphKey, set[str | None]] = {}
        if suspect:
            for glyph in glyphs:
                # Type3 descriptors are not loaded, so a Type3 glyph's
                # candidates are all of the page's Type3 resources, each
                # naming the code through its own /Differences.
                candidates: list[_Candidate] = (
                    [
                        (unicode_map, type3_names[xref].get(glyph.cid))
                        for xref, unicode_map in type3_maps.items()
                    ]
                    if glyph.type3
                    else [
                        (resource.descriptor.to_unicode, glyph.glyph_name or None)
                        for resource in resource_pointers.get(glyph.font_pointer, [])
                    ]
                )
                key = (*_origin_key(*glyph.origin), glyph.unicode)
                fallback = None
                if _is_unresolved(glyph, candidates, mupdf):
                    unresolved.add(key)
                    fallback = _fallback_text(glyph, candidates, mupdf)
                # Every report at this join key must agree, including usable
                # text and ActualText reports which veto a fallback.
                fallback_candidates.setdefault(key, set()).add(fallback)
        recoveries = {
            key: value
            for key, values in fallback_candidates.items()
            # ActualText and suspect ToUnicode continuations can emit values
            # at shifted character origins. Native glyphs do not identify
            # their full extent, so fallback cannot safely join on this page.
            if not has_untracked_extent
            and len(values) == 1
            and (value := next(iter(values))) is not None
        }
        return _GlyphEvidence(
            replacements=(
                (
                    _letter_replacements(
                        glyphs,
                        resource_pointers,
                        mupdf,
                        shifted_values=shifted_values,
                    )
                    if style
                    else {}
                )
                | recoveries
            ),
            unresolved=frozenset(
                key[:2] for key in unresolved if key not in recoveries
            ),
            recoveries=frozenset(recoveries),
        )
    finally:
        for descriptor in descriptors.values():
            mupdf.ll_pdf_drop_font(descriptor)
        for unicode_map in type3_maps.values():
            if unicode_map is not None:
                mupdf.ll_pdf_drop_cmap(unicode_map)


def _spans(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        span
        for block in blocks
        for line in block.get("lines", [])
        for span in line.get("spans", [])
    ]


def _inspection_errors(mupdf: Any) -> tuple[type[Exception], ...]:
    """Failures that glyph inspection logs and survives."""
    return (AttributeError, RuntimeError, TypeError, ValueError, mupdf.FzErrorBase)


def find_glyph_evidence(
    page: Any,
    document: Any,
    block_span_texts: Sequence[Sequence[str]],
    *,
    style: bool,
) -> GlyphFindings:
    """Run the device pass over a page's drawn glyphs when its text calls for it.

    ``block_span_texts`` holds each structured-text block's span texts in
    order. The pass runs only when a block shows a non-text character, or,
    with ``style``, when a CMSY/MSBM resource could need styling, a CMMI
    resource could have drawn a shown oldstyle-figure value, or a standard
    Symbol resource could have drawn a shown U+F000..U+F0FF value. Inspection
    failure is logged and returns an incomplete result.
    """
    import pymupdf.mupdf as mupdf

    suspect_blocks = sum(
        1
        for span_texts in block_span_texts
        if any(
            _is_suspect_character(character)
            for text in span_texts
            for character in text
        )
    )
    nothing = GlyphFindings(
        suspect_blocks=suspect_blocks,
        complete=True,
        replacements={},
        unresolved=frozenset(),
        recoveries=frozenset(),
    )
    if not style and not suspect_blocks:
        return nothing
    texts = [text for span_texts in block_span_texts for text in span_texts]
    try:
        records = page.get_fonts(full=True)
        families = {"cmsy", "msbm"}
        if any(_OLDSTYLE_VALUES.search(text) for text in texts):
            families.add("cmmi")
        may_style = style and any(
            _letter_family(record[3]) in families for record in records
        )
        # Records give each resource's /Subtype and /BaseFont; the resource
        # dictionary itself decides.
        may_symbol = (
            style
            and any(record[2:4] == ("Type1", "Symbol") for record in records)
            and any(_SYMBOL_PRIVATE_USE_VALUES.search(text) for text in texts)
        )
        if not may_style and not may_symbol and not suspect_blocks:
            return nothing
        evidence = _glyph_evidence(
            page,
            document,
            records,
            mupdf,
            style_families=frozenset(families) if may_style else frozenset(),
            symbol_private_use=may_symbol,
            suspect=bool(suspect_blocks),
        )
    except _inspection_errors(mupdf):
        logger.warning("Unable to inspect rendered glyphs", exc_info=True)
        evidence = None
    if evidence is None:
        return replace(nothing, complete=False)
    return replace(
        nothing,
        replacements=evidence.replacements,
        unresolved=evidence.unresolved,
        recoveries=evidence.recoveries,
    )


def restyle_characters(
    characters: Sequence[tuple[str, tuple[float, float]]],
    replacements: Mapping[GlyphKey, str],
) -> tuple[tuple[str | None, ...], frozenset[GlyphKey]] | None:
    """Look up each ``(text, origin)`` character's replacement by its glyph key.

    Returns each character's replacement (None when it has none) and the keys
    used, or None when a character is not a single code point: the span then
    cannot be joined to the drawn glyphs.
    """
    corrected: list[str | None] = []
    keys: set[GlyphKey] = set()
    for original, origin in characters:
        if not isinstance(original, str) or len(original) != 1:
            return None
        key = (*_origin_key(*origin), ord(original))
        corrected.append(replacements.get(key))
        if key in replacements:
            keys.add(key)
    return tuple(corrected), frozenset(keys)


def _restyle(
    source_blocks: list[dict[str, Any]],
    target_blocks: list[dict[str, Any]],
    replacements: Mapping[GlyphKey, str],
) -> set[GlyphKey]:
    source_spans = _spans(source_blocks)
    target_spans = _spans(target_blocks)
    if len(source_spans) != len(target_spans):
        return set()
    applied: set[GlyphKey] = set()
    for source, target in zip(source_spans, target_spans, strict=True):
        characters = source.get("chars", [])
        source_text = "".join(char["c"] for char in characters)
        # MuPDF's dict JSON conversion substitutes U+FFFD for lone surrogates;
        # rawdict retains the original scalar and its character origin.
        dict_text = "".join(
            "\ufffd" if 0xD800 <= ord(char) <= 0xDFFF else char for char in source_text
        )
        target_text = target.get("text", "")
        if target_text not in (source_text, dict_text):
            continue
        restyled = restyle_characters(
            [(char["c"], char["origin"]) for char in characters], replacements
        )
        if restyled is None:
            continue
        applied.update(restyled[1])
    return applied


def _unresolved_block_count(
    source_blocks: list[dict[str, Any]], unresolved: frozenset[OriginKey]
) -> int:
    """Count blocks containing the origin of an unresolved glyph.

    A valid first code point can precede an invalid continuation at a shifted
    origin. The glyph's origin still belongs to that first, valid character.
    """
    return sum(
        1
        for block in source_blocks
        if any(
            isinstance(char["c"], str)
            and len(char["c"]) == 1
            and _origin_key(*char["origin"]) in unresolved
            for span in _spans([block])
            for char in span.get("chars", [])
        )
    )


def unresolved_block_count(
    findings: GlyphFindings,
    source_blocks: list[dict[str, Any]],
    applied: Collection[GlyphKey],
) -> int:
    """Count ``rawdict`` blocks holding an unresolved glyph.

    ``applied`` holds the replacement keys that structured-text characters
    joined: a proven glyph name alone is not recovery. An incomplete pass
    counts every suspect block, so the warning fails closed while letter
    styles fail open.
    """
    if not findings.complete:
        return findings.suspect_blocks
    if not findings.found:
        return 0
    return _unresolved_block_count(
        source_blocks,
        findings.unresolved
        | frozenset(key[:2] for key in findings.recoveries if key not in applied),
    )


def _inspect(page: Any, document: Any, raw_blocks: list[dict[str, Any]]) -> int:
    import pymupdf as fitz
    import pymupdf.mupdf as mupdf

    findings = find_glyph_evidence(
        page,
        document,
        [[span.get("text", "") for span in _spans([block])] for block in raw_blocks],
        style=False,
    )
    if not findings.found:
        # Nothing to join: the count is zero, or fails closed.
        return unresolved_block_count(findings, [], frozenset())
    try:
        raw = page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_IMAGES)
        source_blocks = raw.get("blocks", [])
        applied = (
            _restyle(source_blocks, raw_blocks, findings.replacements)
            if findings.replacements
            else set()
        )
        # Metadata performs the same join without changing its input.
        return unresolved_block_count(findings, source_blocks, applied)
    except _inspection_errors(mupdf):
        logger.warning("Unable to inspect rendered glyphs", exc_info=True)
        return findings.suspect_blocks


def count_unresolved_glyph_blocks(
    page: Any, document: Any, raw_blocks: list[dict[str, Any]]
) -> int:
    """Count unresolved-glyph blocks without styling any text.

    ``raw_blocks`` is the page's ``get_text("dict")`` block list and is left
    unchanged. The device pass runs only when a block shows a non-text
    character, so the count is positive exactly when the extraction warning's
    would be. If glyph inspection fails, every block with a non-text character
    counts: the reliability warning fails closed.
    """
    return _inspect(page, document, raw_blocks)
