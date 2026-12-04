"""Pinyin pre-computation for tag names.

The result of compute() is persisted on the tag row when the tag is saved,
so search never runs pypinyin at query time. Both the full pinyin
(letters only, lower-case, no separators) and the initials (first letter of
every Chinese syllable, latin/digit runs kept verbatim and lower-cased)
are produced here.
"""
from __future__ import annotations

from pypinyin import Style, lazy_pinyin


def _clean(chunks: list[str]) -> str:
    joined = "".join(chunks)
    return "".join(ch for ch in joined if ch.isalnum()).lower()


def compute(text: str) -> tuple[str, str]:
    """Return (pinyin_full, pinyin_initials) for text.

    Polyphonic characters use pypinyin default (most common) reading. For
    non-Chinese input the original characters are kept, so "AI 营销"
    becomes "aiyingxiao" / "aiyx".
    """
    if not text:
        return "", ""

    full = _clean(lazy_pinyin(text))
    initials = _clean(lazy_pinyin(text, style=Style.FIRST_LETTER))
    return full, initials


def first_letters(text: str) -> str:
    """Convenience helper: only the initials string."""
    return compute(text)[1]