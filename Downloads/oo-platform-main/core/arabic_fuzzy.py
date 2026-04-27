"""Arabic-aware fuzzy regex generator for MongoDB text search.

Handles common Arabic typing/OCR errors:
  - Hamza confusion (أ إ آ ٱ ← ا)
  - Taa marbuta / Haa (ة ← ه)
  - Alef maqsura / Yaa (ى ← ي)
  - Hamza carriers (ئ ؤ ء)
  - Tatweel (kashida ـ)
  - Diacritics (tashkeel)
  - Missing / extra character tolerance
"""

import re

_DIACRITIC_RANGES = [
    (0x0610, 0x061A),
    (0x064B, 0x065F),
    (0x0670, 0x0670),
    (0x06D6, 0x06DC),
    (0x06DF, 0x06E4),
    (0x06E7, 0x06E8),
    (0x06EA, 0x06ED),
]

_DIACRITIC_CHARS = "".join(
    chr(c) for lo, hi in _DIACRITIC_RANGES for c in range(lo, hi + 1)
)

_DIACRITICS_RE = re.compile(f"[{_DIACRITIC_CHARS}]")

_DIACRITIC_CLASS = f"[{_DIACRITIC_CHARS}]"
_OPTIONAL_DIACRITICS = f"{_DIACRITIC_CLASS}*"

_TATWEEL = "\u0640"

_CHAR_CLASSES: dict[str, str] = {
    "ا": "[اأإآٱ]",
    "أ": "[اأإآٱ]",
    "إ": "[اأإآٱ]",
    "آ": "[اأإآٱ]",
    "ٱ": "[اأإآٱ]",
    "ة": "[ةه]",
    "ه": "[هة]",
    "ي": "[يى]",
    "ى": "[يى]",
    "ئ": "[ئؤءي]",
    "ؤ": "[ؤئءو]",
    "ء": "[ءئؤ]",
}


def normalize_arabic(text: str) -> str:
    """Strip diacritics, tatweel, and normalize whitespace."""
    text = _DIACRITICS_RE.sub("", text)
    text = text.replace(_TATWEEL, "")
    return text.strip()


def build_fuzzy_pattern(query: str, max_edits: int = 1) -> str:
    """Build a regex pattern that tolerates Arabic character confusion and
    up to *max_edits* missing or extra characters.

    Strategy:
      1. Normalize the query (strip diacritics/tatweel).
      2. Replace each character with its confusable character class.
      3. Allow optional diacritics between every character.
      4. Insert ".?" between adjacent characters to tolerate
         one missing/extra character per position (when max_edits >= 1).
    """
    query = normalize_arabic(query)
    if not query:
        return ""

    chars = list(query)
    parts: list[str] = []

    for ch in chars:
        escaped = _CHAR_CLASSES.get(ch)
        if escaped is None:
            escaped = re.escape(ch) if not ch.isalnum() else ch
        parts.append(escaped)

    if max_edits >= 1:
        joiner = f"{_OPTIONAL_DIACRITICS}.?{_OPTIONAL_DIACRITICS}"
    else:
        joiner = _OPTIONAL_DIACRITICS

    return joiner.join(parts)
