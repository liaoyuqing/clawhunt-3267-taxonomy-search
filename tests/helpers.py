from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.entities import TagDict
from app.services.tag_service import TagService

ORG = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE = uuid.UUID("22222222-2222-2222-2222-222222222222")
ORG_B = uuid.UUID("33333333-3333-3333-3333-333333333333")
SITE_B = uuid.UUID("44444444-4444-4444-4444-444444444444")

# Every request must carry a tenant; tests pass these headers by default.
TENANT_HEADERS = {"X-Org-Id": str(ORG), "X-Site-Id": str(SITE)}
TENANT_B_HEADERS = {"X-Org-Id": str(ORG_B), "X-Site-Id": str(SITE_B)}


def make_dict(
    session: Session,
    code: str,
    name: str,
    *,
    org_id: uuid.UUID = ORG,
    site_id: uuid.UUID = SITE,
) -> TagDict:
    d = TagDict(org_id=org_id, site_id=site_id, code=code, name=name)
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
        org_id=d.org_id,
        site_id=d.site_id,
        dict_id=d.id,
        name=name,
        aliases=aliases,
        parent_id=parent_id,
        sort_order=sort_order,
    )
