from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.entities import TagDict
from app.services.tag_service import TagService

ORG = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE = uuid.UUID("22222222-2222-2222-2222-222222222222")


def make_dict(session: Session, code: str, name: str) -> TagDict:
    d = TagDict(org_id=ORG, site_id=SITE, code=code, name=name)
    session.add(d)
    session.flush()
    return d


def make_tag(
    session: Session,
    d: TagDict,
    name: str,
    *,
    aliases: list[str] | None = None,
    parent_id=None,
    sort_order: int = 0,
):
    return TagService.create(
        session,
        org_id=ORG,
        site_id=SITE,
        dict_id=d.id,
        name=name,
        aliases=aliases,
        parent_id=parent_id,
        sort_order=sort_order,
    )