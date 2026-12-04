"""Pinyin pre-computation for tag names.

The result of compute() is persisted on the tag row when the tag is saved,
so search never runs pypinyin at query time. Both the full pinyin
(letters only, lower-case, no separators) and the initials (first letter of
every Chinese syllable, latin/digit runs kept verbatim and lower-cased)
are produced here.

alias_pinyin() is the single canonical way to turn a tag's alias list into
the stored search blob. It is imported by app/services/tag_sync.py at runtime
and by migrations/versions/0002_tag_pinyin.py during backfill, so the stored
format can never drift between the two.
"""
from __future__ import annotations

from pypinyin import Style, lazy_pinyin

# One search token per line. Each alias contributes two tokens: its full
# pinyin and its initials. A newline can never appear inside a token, so
# exact / prefix checks can rely on the line boundary.
ALIAS_SEPARATOR = "\n"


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


def alias_pinyin(aliases: list[str] | None) -> str:
    """Flatten an alias list into the stored, newline-separated token blob.

    Every non-empty alias contributes its full pinyin and its initials as two
    separate tokens. Duplicates are collapsed while keeping first-seen order.
    """
    if not aliases:
        return ""
    tokens: list[str] = []
    seen: set[str] = set()
    for alias in aliases:
        if not alias:
            continue
        full, initials = compute(alias)
        for token in (full, initials):
            if token and token not in seen:
                seen.add(token)
                tokens.append(token)
    return ALIAS_SEPARATOR.join(tokens)
