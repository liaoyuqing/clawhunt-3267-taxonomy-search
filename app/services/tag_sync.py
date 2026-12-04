"""Keep derived columns (pinyin, alias pinyin, materialised path) in sync.

Every write to a tag must pass through this module. Two entry points exist:

* TagService in app/services/tag_service.py calls recompute_derived() explicitly;
* SQLAlchemy mapper events on Tag (before_insert / before_update) call the same
  computation, so an ORM UPDATE that bypasses the service is still covered.

Both routes share one implementation, so a rename can never leave a stale
pinyin index behind.
"""
from __future__ import annotations

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.domain.pinyin import compute
from app.models.entities import Tag


def _alias_pinyin(aliases: list[str] | None) -> str:
    if not aliases:
        return ""
    chunks: list[str] = []
    for alias in aliases:
        if not alias:
            continue
        full, initials = compute(alias)
        chunks.append(full + "|" + initials)
    return "\n".join(chunks)


def _build_path(tag: Tag, session: Session | None) -> str:
    """Materialise the ancestor path from parent_id."""
    names: list[str] = [tag.name]
    seen: set = set()
    parent_id = tag.parent_id
    while parent_id is not None and session is not None:
        if parent_id in seen:
            break
        seen.add(parent_id)
        parent = session.get(Tag, parent_id)
        if parent is None:
            break
        names.append(parent.name)
        parent_id = parent.parent_id
    return "/".join(reversed(names))


def recompute_derived(tag: Tag, session: Session | None = None) -> None:
    """Recompute all derived columns on tag in place."""
    full, initials = compute(tag.name or "")
    tag.pinyin_full = full
    tag.pinyin_initials = initials
    tag.aliases_pinyin = _alias_pinyin(tag.aliases)
    tag.path = _build_path(tag, session)


@event.listens_for(Tag, "before_insert")
def _before_insert(_mapper, connection, target: Tag) -> None:
    full, initials = compute(target.name or "")
    target.pinyin_full = full
    target.pinyin_initials = initials
    target.aliases_pinyin = _alias_pinyin(target.aliases)


@event.listens_for(Tag, "before_update")
def _before_update(_mapper, connection, target: Tag) -> None:
    # Safety net that keeps the pinyin index correct even when a tag is
    # updated without going through TagService.
    full, initials = compute(target.name or "")
    target.pinyin_full = full
    target.pinyin_initials = initials
    target.aliases_pinyin = _alias_pinyin(target.aliases)