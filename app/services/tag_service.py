"""Single write path for tags.

create / rename / import all funnel through recompute_derived() (shared with
the SQLAlchemy mapper events in tag_sync), which is what guarantees that the
stored pinyin index is refreshed on every save -- including a rename.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Tag
from app.services.tag_sync import recompute_derived


class TagService:
    @staticmethod
    def create(
        session: Session,
        *,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        dict_id: uuid.UUID,
        name: str,
        aliases: list[str] | None = None,
        parent_id: uuid.UUID | None = None,
        sort_order: int = 0,
        created_by: uuid.UUID | None = None,
    ) -> Tag:
        tag = Tag(
            org_id=org_id,
            site_id=site_id,
            dict_id=dict_id,
            name=name,
            aliases=list(aliases or []),
            parent_id=parent_id,
            sort_order=sort_order,
            created_by=created_by,
        )
        recompute_derived(tag, session)
        session.add(tag)
        session.flush()
        return tag

    @staticmethod
    def rename(session: Session, tag: Tag, new_name: str, aliases: list[str] | None = None) -> Tag:
        """Rename a tag and refresh its stored pinyin in the same transaction."""
        tag.name = new_name
        if aliases is not None:
            tag.aliases = list(aliases)
        recompute_derived(tag, session)
        session.add(tag)
        session.flush()
        TagService._refresh_descendant_paths(session, tag)
        return tag

    @staticmethod
    def save(session: Session, tag: Tag) -> Tag:
        """Persist an arbitrary tag change through the shared write path."""
        recompute_derived(tag, session)
        session.add(tag)
        session.flush()
        return tag

    @staticmethod
    def import_many(
        session: Session,
        rows: list[dict],
        *,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        created_by: uuid.UUID | None = None,
    ) -> list[Tag]:
        """Bulk import. Parents must appear before children in the list."""
        created: list[Tag] = []
        for row in rows:
            tag = TagService.create(
                session,
                org_id=org_id,
                site_id=site_id,
                dict_id=row["dict_id"],
                name=row["name"],
                aliases=row.get("aliases"),
                parent_id=row.get("parent_id"),
                sort_order=row.get("sort_order", 0),
                created_by=created_by,
            )
            created.append(tag)
        return created

    @staticmethod
    def _refresh_descendant_paths(session: Session, parent: Tag) -> None:
        children = session.scalars(select(Tag).where(Tag.parent_id == parent.id)).all()
        for child in children:
            recompute_derived(child, session)
            session.add(child)
            session.flush()
            TagService._refresh_descendant_paths(session, child)