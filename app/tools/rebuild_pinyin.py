"""Recompute persisted pinyin columns for every live tag.

Usage:
    python -m app.tools.rebuild_pinyin

Reads DATABASE_URL from the environment. Safe to run repeatedly.
"""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models.entities import Tag
from app.services.tag_sync import recompute_derived


def main() -> int:
    count = 0
    with SessionLocal() as session:
        tags = session.scalars(select(Tag).where(Tag.deleted_at.is_(None))).all()
        for tag in tags:
            recompute_derived(tag, session)
            session.add(tag)
            count += 1
        session.commit()
    print(f"rebuilt pinyin for {count} tags")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())