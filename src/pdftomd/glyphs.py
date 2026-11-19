"""Font-encoded math/symbol character translation tables and decoders."""

from __future__ import annotations

from pdftomd.fonts import is_font_in_to_unicode_set

# Math and symbol font translation tables.
CMSY_MAP: dict[int, str] = {
    0x00: "−",  # minus
    0x01: "⋅",  # cdot
    0x02: "×",  # times
    0x03: "*",  # asterisk
    0x04: "÷",  # div
    0x05: "◇",  # diamond
    0x06: "±",  # pm
    0x07: "∓",  # mp
    0x08: "⊕",  # oplus
    0x09: "⊖",  # ominus
    0x0A: "⊗",  # otimes
    0x0B: "⊘",  # oslash
    0x0C: "⊙",  # odot
    0x0D: "◯",  # bigcirc
    0x0E: "∘",  # circ
    0x0F: "∙",  # bullet
    0x10: "≍",  # asymp
    0x11: "≡",  # equiv
    0x12: "⊆",  # subseteq
    0x13: "⊇",  # supseteq
    0x14: "≤",  # le
    0x15: "≥",  # ge
    0x16: "≼",  # preceq
    0x17: "≽",  # succeq
    0x18: "∼",  # sim
    0x19: "≈",  # approx
    0x1A: "⊂",  # subset
    0x1B: "⊃",  # supset
    0x1C: "≪",  # ll
    0x1D: "≫",  # gg
    0x1E: "≺",  # prec
    0x1F: "≻",  # succ
    0x20: "←",  # leftarrow
    0x21: "→",  # rightarrow
    0x22: "↑",  # uparrow
    0x23: "↓",  # downarrow
    0x24: "↔",  # leftrightarrow
    0x25: "↗",  # nearrow
    0x26: "↘",  # searrow
    0x27: "≃",  # simeq
    0x28: "⇐",  # Leftarrow
    0x29: "⇒",  # Rightarrow
    0x2A: "⇑",  # Uparrow
    0x2B: "⇓",  # Downarrow
    0x2C: "⇔",  # Leftrightarrow
    0x2D: "↖",  # nwarrow
    0x2E: "↙",  # swarrow
    0x2F: "∝",  # propto
    0x30: "′",  # prime
    0x31: "∞",  # infty
    0x32: "∈",  # in
    0x33: "∋",  # ni
    0x34: "△",  # bigtriangleup
    0x35: "▽",  # bigtriangledown
    0x36: "/",  # slash
    0x37: "|",  # mid
    0x38: "∀",  # forall
    0x39: "∃",  # exists
    0x3A: "¬",  # neg
    0x3B: "∅",  # emptyset
    0x3C: "ℜ",  # Re
    0x3D: "ℑ",  # Im
    0x3E: "⊤",  # top
    0x3F: "⊥",  # bot / perp
    0x40: "ℵ",  # aleph
    0x41: "𝒜",
    0x42: "ℬ",
    0x43: "𝒞",
    0x44: "𝒟",
    0x45: "ℰ",
    0x46: "ℱ",
    0x47: "𝒢",
    0x48: "ℋ",
    0x49: "ℐ",
    0x4A: "𝒥",
    0x4B: "𝒦",
    0x4C: "ℒ",
    0x4D: "ℳ",
    0x4E: "𝒩",
    0x4F: "𝒪",
    0x50: "𝒫",
    0x51: "𝒬",
    0x52: "ℛ",
    0x53: "𝒮",
    0x54: "𝒯",
    0x55: "𝒰",
    0x56: "𝒱",
    0x57: "𝒲",
    0x58: "𝒳",
    0x59: "𝒴",
    0x5A: "𝒵",
    0x5B: "∪",  # cup
    0x5C: "∩",  # cap
    0x5D: "⊎",  # uplus
    0x5E: "∧",  # wedge
    0x5F: "∨",  # vee
    0x60: "⊢",  # vdash
    0x61: "⊣",  # dashv
    0x62: "⌊",  # lfloor
    0x63: "⌋",  # rfloor
    0x64: "⌈",  # lceil
    0x65: "⌉",  # rceil
    0x66: "{",  # lbrace
    0x67: "}",  # rbrace
    0x68: "⟨",  # langle
    0x69: "⟩",  # rangle
    0x6A: "|",  # vert
    0x6B: "∥",  # Vert
    0x6C: "↕",  # updownarrow
    0x6D: "⇕",  # Updownarrow
    0x6E: "∖",  # backslash
    0x6F: "≀",  # wr
    0x70: "√",  # surd / sqrt
    0x71: "⨿",  # amalg
    0x72: "∇",  # nabla
    0x73: "∫",  # int
    0x74: "⊔",  # sqcup
    0x75: "⊓",  # sqcap
    0x76: "⊑",  # sqsubseteq
    0x77: "⊒",  # sqsupseteq
    0x78: "§",  # section
    0x79: "†",  # dagger
    0x7A: "‡",  # ddagger
    0x7B: "¶",  # paragraph
    0x7C: "♣",  # clubsuit
    0x7D: "♢",  # diamondsuit
    0x7E: "♡",  # heartsuit
    0x7F: "♠",  # spadesuit
}

CMMI_MAP: dict[int, str] = {
    0x00: "Γ",
    0x01: "Δ",
    0x02: "Θ",
    0x03: "Λ",
    0x04: "Ξ",
    0x05: "Π",
    0x06: "Σ",
    0x07: "Υ",
    0x08: "Φ",
    0x09: "Ψ",
    0x0A: "Ω",
    0x0B: "α",
    0x0C: "β",
    0x0D: "γ",
    0x0E: "δ",
    0x0F: "ϵ",
    0x10: "ζ",
    0x11: "η",
    0x12: "θ",
    0x13: "ι",
    0x14: "κ",
    0x15: "λ",
    0x16: "μ",
    0x17: "ν",
    0x18: "ξ",
    0x19: "π",
    0x1A: "ρ",
    0x1B: "σ",
    0x1C: "τ",
    0x1D: "υ",
    0x1E: "ϕ",
    0x1F: "χ",
    0x20: "ψ",
    0x21: "ω",
    0x22: "ε",
    0x23: "ϑ",
    0x24: "ϖ",
    0x25: "ϱ",
    0x26: "ς",
    0x27: "φ",
    0x28: "↼",
    0x29: "↽",
    0x2A: "⇀",
    0x2B: "⇁",
    # 0x2C-0x3F follow the standard TeX cmmi10 encoding vector (verified
    # against the cmmi10 AFM shipped with BaKoMa CM and matplotlib).
    0x2C: "↩",  # arrowhookleft (\lhook)
    0x2D: "↪",  # arrowhookright (\rhook)
    0x2E: "▷",  # triangleright
    0x2F: "◁",  # triangleleft
    # 0x30-0x39 are the oldstyle figures; Unicode has no separate codepoints
    # for them, so they decode to the plain ASCII digits.
    0x30: "0",  # zerooldstyle
    0x31: "1",  # oneoldstyle
    0x32: "2",  # twooldstyle
    0x33: "3",  # threeoldstyle
    0x34: "4",  # fouroldstyle
    0x35: "5",  # fiveoldstyle
    0x36: "6",  # sixoldstyle
    0x37: "7",  # sevenoldstyle
    0x38: "8",  # eightoldstyle
    0x39: "9",  # nineoldstyle
    0x3A: ".",  # period
    0x3B: ",",  # comma
    0x3C: "<",  # less
    0x3D: "/",  # slash
    0x3E: ">",  # greater
    0x3F: "⋆",  # star
    0x40: "∂",  # partialdiff
    # 0x41-0x5A and 0x61-0x7A are italic A-Z / a-z and pass through unchanged.
    0x5B: "♭",  # flat
    0x5C: "♮",  # natural
    0x5D: "♯",  # sharp
    0x5E: "⌣",  # slurbelow (smile)
    0x5F: "⌢",  # slurabove (frown)
    0x60: "ℓ",  # lscript
    0x7B: "ı",  # dotlessi
    0x7C: "ȷ",  # dotlessj
    0x7D: "℘",  # weierstrass
}

SYMBOL_MAP: dict[int, str] = {
    0x20: " ",
    0x21: "!",
    0x22: "∀",
    0x23: "#",
    0x24: "∃",
    0x25: "%",
    0x26: "&",
    0x27: "∍",
    0x28: "(",
    0x29: ")",
    0x2A: "∗",
    0x2B: "+",
    0x2C: ",",
    0x2D: "−",
    0x2E: ".",
    0x2F: "/",
    0x30: "0",
    0x31: "1",
    0x32: "2",
    0x33: "3",
    0x34: "4",
    0x35: "5",
    0x36: "6",
    0x37: "7",
    0x38: "8",
    0x39: "9",
    0x3A: ":",
    0x3B: ";",
    0x3C: "<",
    0x3D: "=",
    0x3E: ">",
    0x3F: "?",
    0x40: "≅",
    0x41: "Α",
    0x42: "Β",
    0x43: "Χ",
    0x44: "Δ",
    0x45: "Ε",
    0x46: "Φ",
    0x47: "Γ",
    0x48: "Η",
    0x49: "Ι",
    0x4A: "ϑ",
    0x4B: "Κ",
    0x4C: "Λ",
    0x4D: "Μ",
    0x4E: "Ν",
    0x4F: "Ο",
    0x50: "Π",
    0x51: "Θ",
    0x52: "Ρ",
    0x53: "Σ",
    0x54: "Τ",
    0x55: "Υ",
    0x56: "ς",
    0x57: "Ω",
    0x58: "Ξ",
    0x59: "Ψ",
    0x5A: "Ζ",
    0x5B: "[",
    0x5C: "∴",
    0x5D: "]",
    0x5E: "⊥",
    0x5F: "_",
    0x60: "‾",
    0x61: "α",
    0x62: "β",
    0x63: "χ",
    0x64: "δ",
    0x65: "ε",
    0x66: "ϕ",
    0x67: "γ",
    0x68: "η",
    0x69: "ι",
    0x6A: "φ",
    0x6B: "κ",
    0x6C: "λ",
    0x6D: "μ",
    0x6E: "ν",
    0x6F: "ο",
    0x70: "π",
    0x71: "θ",
    0x72: "ρ",
    0x73: "σ",
    0x74: "τ",
    0x75: "υ",
    0x76: "ϖ",
    0x77: "ω",
    0x78: "ξ",
    0x79: "ψ",
    0x7A: "ζ",
    0x7B: "{",
    0x7C: "|",
    0x7D: "}",
    0x7E: "∼",
    0xA0: " ",
    0xA1: "ϒ",
    0xA2: "′",
    0xA3: "≤",
    0xA4: "⁄",
    0xA5: "∞",
    0xA6: "ƒ",
    0xA7: "♣",
    0xA8: "♦",
    0xA9: "♥",
    0xAA: "♠",
    0xAB: "↔",
    0xAC: "←",
    0xAD: "↑",
    0xAE: "→",
    0xAF: "↓",
    0xB0: "°",
    0xB1: "±",
    0xB2: "″",
    0xB3: "≥",
    0xB4: "×",
    0xB5: "∝",
    0xB6: "∂",
    0xB7: "•",
    0xB8: "÷",
    0xB9: "≠",
    0xBA: "≡",
    0xBB: "≈",
    0xBC: "…",
    0xBD: "│",
    0xBE: "─",
    0xBF: "↵",
    0xC0: "ℵ",
    0xC1: "ℑ",
    0xC2: "ℜ",
    0xC3: "℘",
    0xC4: "⊗",
    0xC5: "⊕",
    0xC6: "∅",
    0xC7: "∩",
    0xC8: "∪",
    0xC9: "⊃",
    0xCA: "⊇",
    0xCB: "⊄",
    0xCC: "⊂",
    0xCD: "⊆",
    0xCE: "∈",
    0xCF: "∉",
    0xD0: "∠",
    0xD1: "∇",
    0xD2: "®",
    0xD3: "©",
    0xD4: "™",
    0xD5: "∏",
    0xD6: "√",
    0xD7: "⋅",
    0xD8: "¬",
    0xD9: "∧",
    0xDA: "∨",
    0xDB: "⇔",
    0xDC: "⇐",
    0xDD: "⇑",
    0xDE: "⇒",
    0xDF: "⇓",
    0xE0: "◇",
    0xE1: "⟨",
    0xE2: "®",
    0xE3: "©",
    0xE4: "™",
    0xE5: "∑",
    0xE6: "⎛",
    0xE7: "⎜",
    0xE8: "⎝",
    0xE9: "⎡",
    0xEA: "⎢",
    0xEB: "⎣",
    0xEC: "⎧",
    0xED: "⎨",
    0xEE: "⎩",
    0xEF: "⎪",
    0xF1: "⟩",
    0xF2: "∫",
    0xF3: "⌠",
    0xF4: "⎮",
    0xF5: "⌡",
    0xF6: "⎞",
    0xF7: "⎟",
    0xF8: "⎠",
    0xF9: "⎤",
    0xFA: "⎥",
    0xFB: "⎦",
    0xFC: "⎫",
    0xFD: "⎬",
    0xFE: "⎭",
}

MSAM_MAP: dict[int, str] = {
    0x02: "⊞",
    0x03: "⊟",
    0x04: "⊠",
    0x05: "⊡",
    0x08: "⊲",
    0x09: "⊳",
    0x0A: "⊴",
    0x0B: "⊵",
    0x10: "⩽",
    0x11: "⩾",
    0x12: "⪕",
    0x13: "⪖",
    0x14: "⪅",
    0x15: "⪆",
    0x16: "⪇",
    0x17: "⪈",
    0x18: "⪉",
    0x19: "⪊",
    0x20: "⟵",
    0x21: "⟶",
    0x28: "⟸",
    0x29: "⟹",
    0x2C: "⟺",
    0x30: "∄",
    0x38: "⊾",
    0x39: "⊿",
    0x48: "ℏ",
    0x66: "∴",
    0x67: "∵",
    0x70: "□",
    0x71: "■",
    0x72: "▲",
    0x73: "▼",
    0x74: "◆",
    0x75: "◇",
}

MSBM_MAP: dict[int, str] = {
    0x02: "⊞",
    0x03: "⊟",
    0x04: "⊠",
    0x05: "⊡",
    0x0A: "⊚",
    0x0B: "⊛",
    0x0C: "⊝",
    0x10: "⩽",
    0x11: "⩾",
    0x12: "⪕",
    0x13: "⪖",
    0x14: "⪅",
    0x15: "⪆",
    0x16: "⪇",
    0x17: "⪈",
    0x18: "⪉",
    0x19: "⪊",
    0x20: "⟵",
    0x21: "⟶",
    0x24: "⟷",
    0x28: "⟸",
    0x29: "⟹",
    0x2C: "⟺",
    0x30: "∄",
    0x38: "⊾",
    0x39: "⊿",
    # Blackboard Bold A-Z
    0x41: "𝔸",
    0x42: "𝔹",
    0x43: "ℂ",
    0x44: "𝔻",
    0x45: "𝔼",
    0x46: "𝔽",
    0x47: "𝔾",
    0x48: "ℍ",
    0x49: "𝕀",
    0x4A: "𝕁",
    0x4B: "𝕂",
    0x4C: "𝕃",
    0x4D: "𝕄",
    0x4E: "ℕ",
    0x4F: "𝕆",
    0x50: "ℙ",
    0x51: "ℚ",
    0x52: "ℝ",
    0x53: "𝕊",
    0x54: "𝕋",
    0x55: "𝕌",
    0x56: "𝕍",
    0x57: "𝕎",
    0x58: "𝕏",
    0x59: "𝕐",
    0x5A: "ℤ",
    0x66: "∴",
    0x67: "∵",
    0x6B: "𝕜",
    0x70: "□",
    0x71: "■",
    0x72: "▲",
    0x73: "▼",
}

# Some TeX producers create a malformed subset of Computer Modern math
# symbols. Its bogus character codes are consistently exposed by PDF readers
# as these Latin-1 characters rather than their intended ASCII operators.
TEX_CM_MATH_SYMBOLS_BUG_MAP: dict[str, str] = {
    "¼": "=",
    "½": "-",
    "þ": "+",
    "ð": "(",
    "Þ": ")",
}

SUBSCRIPT_MAP: dict[str, str] = {
    "0": "₀",
    "1": "₁",
    "2": "₂",
    "3": "₃",
    "4": "₄",
    "5": "₅",
    "6": "₆",
    "7": "₇",
    "8": "₈",
    "9": "₉",
    "+": "₊",
    "-": "₋",
    "=": "₌",
    "(": "₍",
    ")": "₎",
    "a": "ₐ",
    "e": "ₑ",
    "h": "ₕ",
    "i": "ᵢ",
    "j": "ⱼ",
    "k": "ₖ",
    "l": "ₗ",
    "m": "ₘ",
    "n": "ₙ",
    "o": "ₒ",
    "p": "ₚ",
    "r": "ᵣ",
    "s": "ₛ",
    "t": "ₜ",
    "u": "ᵤ",
    "v": "ᵥ",
    "x": "ₓ",
    "β": "ᵦ",
    "γ": "ᵧ",
    "ρ": "ᵨ",
    "ϕ": "ᵩ",
    "χ": "ᵪ",
}

SUPERSCRIPT_MAP: dict[str, str] = {
    "0": "⁰",
    "1": "¹",
    "2": "²",
    "3": "³",
    "4": "⁴",
    "5": "⁵",
    "6": "⁶",
    "7": "⁷",
    "8": "⁸",
    "9": "⁹",
    "+": "⁺",
    "-": "⁻",
    "=": "⁼",
    "(": "⁽",
    ")": "⁾",
    "a": "ᵃ",
    "b": "ᵇ",
    "c": "ᶜ",
    "d": "ᵈ",
    "e": "ᵉ",
    "f": "ᶠ",
    "g": "ᵍ",
    "h": "ʰ",
    "i": "ⁱ",
    "j": "ʲ",
    "k": "ᵏ",
    "l": "ˡ",
    "m": "ᵐ",
    "n": "ⁿ",
    "o": "ᵒ",
    "p": "ᵖ",
    "r": "ʳ",
    "s": "ˢ",
    "t": "ᵗ",
    "u": "ᵘ",
    "v": "ᵛ",
    "w": "ʷ",
    "x": "ˣ",
    "y": "ʸ",
    "z": "ᶻ",
    "A": "ᴬ",
    "B": "ᴮ",
    "D": "ᴰ",
    "E": "ᴱ",
    "G": "ᴳ",
    "H": "ᴴ",
    "I": "ᴵ",
    "J": "ᴶ",
    "K": "ᴷ",
    "L": "ᴸ",
    "M": "ᴹ",
    "N": "ᴺ",
    "O": "ᴼ",
    "P": "ᴾ",
    "R": "ᴿ",
    "T": "ᵀ",
    "U": "ᵁ",
    "V": "ⱽ",
    "W": "ᵂ",
    "α": "ᵅ",
    "β": "ᵝ",
    "γ": "ᵞ",
    "δ": "ᵟ",
    "ϵ": "ᵋ",
    "θ": "ᶿ",
    "ι": "ᶥ",
    "ϕ": "ᶲ",
    "χ": "ᵡ",
    "⊥": "⊥",
}


def to_subscript(text: str) -> str:
    """Convert characters in a string to their Unicode subscript equivalents.

    Args:
        text: String containing alphanumeric characters, signs, or Greek letters to convert.

    Returns:
        String containing Unicode subscript equivalents (e.g. 'x₁', 'H₂O')
        with unmapped characters preserved as-is.
    """
    return "".join(SUBSCRIPT_MAP.get(c, c) for c in text)


def to_superscript(text: str) -> str:
    """Convert characters in a string to their Unicode superscript equivalents.

    Args:
        text: String containing alphanumeric characters, signs, or Greek letters to convert.

    Returns:
        String containing Unicode superscript equivalents (e.g. 'x²', 'e⁻ˣ')
        with unmapped characters preserved as-is.
    """
    return "".join(SUPERSCRIPT_MAP.get(c, c) for c in text)


def decode_math_char(
    c: str,
    font: str,
    fonts_with_to_unicode: set[str] | None = None,
) -> str:
    """Decode math font character code(s) to Unicode equivalents.

    Translates font-encoded glyphs from TeX Computer Modern (CMSY, CMMI), AMS Math
    (MSAM, MSBM), Adobe Symbol / SymbolMT, and TeXCMMathsSymbol font encodings into
    standard mathematical Unicode characters. If the font includes a valid /ToUnicode
    mapping (present in fonts_with_to_unicode), re-decoding is skipped to prevent
    corrupting already-clean Unicode/ASCII text.

    Args:
        c: Single character string (or character sequence) to decode.
        font: Font name string (e.g. 'CMSY', 'CMMI', 'Symbol', 'MSAM', 'MSBM',
            'TeXCMMathsSymbol') identifying encoding tables.
        fonts_with_to_unicode: Optional set of font names that possess valid /ToUnicode
            mappings. If `font` matches an entry in this set, translation is skipped.

    Returns:
        Decoded Unicode math character string, or original character(s) if unmapped.
    """
    if not c or not font:
        return c
    if fonts_with_to_unicode and is_font_in_to_unicode_set(font, fonts_with_to_unicode):
        return c
    if len(c) > 1:
        return "".join(decode_math_char(ch, font, fonts_with_to_unicode) for ch in c)

    font_lower = font.lower()
    code = ord(c)

    # Computer-Modern / TeX math fonts must win over the generic "symbol"
    # substring test below: names such as "TeXCMMathsSymbol" contain "symbol"
    # but are not Adobe Symbol fonts and must not be decoded as one.
    is_cm_math_font = any(
        cm_name in font_lower
        for cm_name in ("cmsy", "cmmi", "cmex", "msam", "msbm", "texcm")
    )
    is_symbol_font = not is_cm_math_font and any(
        symbol_name in font_lower
        for symbol_name in ("symbol", "standardsyml", "symbolmt")
    )

    # TeX's malformed CMMathSymbols subset has known, producer-specific
    # character-code substitutions. Its encoding matches no standard table, so
    # anything outside the repair map is left untouched rather than guessed at.
    if "texcmmathssymbol" in font_lower:
        return TEX_CM_MATH_SYMBOLS_BUG_MAP.get(c, c)

    # Windows Symbol encodings commonly expose their 8-bit glyph codes in the
    # Private Use Area (U+F000--U+F0FF). Normalize to the underlying code
    # before looking it up in the Adobe Symbol translation table.
    if 0xF000 <= code <= 0xF0FF and is_symbol_font:
        code -= 0xF000
        c = chr(code)

    if "cmsy" in font_lower:
        if code in CMSY_MAP:
            return CMSY_MAP[code]
    elif "cmmi" in font_lower:
        if code in CMMI_MAP:
            return CMMI_MAP[code]
    elif "msbm" in font_lower:
        if code in MSBM_MAP:
            return MSBM_MAP[code]
    elif "msam" in font_lower:
        if code in MSAM_MAP:
            return MSAM_MAP[code]
    elif is_symbol_font:
        if code in SYMBOL_MAP:
            return SYMBOL_MAP[code]
    elif "math" in font_lower:
        if code in CMSY_MAP:
            return CMSY_MAP[code]
        if code in SYMBOL_MAP:
            return SYMBOL_MAP[code]
    return c


__all__ = [
    "CMSY_MAP",
    "CMMI_MAP",
    "SYMBOL_MAP",
    "MSAM_MAP",
    "MSBM_MAP",
    "TEX_CM_MATH_SYMBOLS_BUG_MAP",
    "SUBSCRIPT_MAP",
    "SUPERSCRIPT_MAP",
    "to_subscript",
    "to_superscript",
    "decode_math_char",
]
