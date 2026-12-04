"""Seed fictional demo data (three dictionaries, a small tag tree).

Usage:
    python -m app.tools.seed_demo

This is only for a manual smoke test; tests build their own data.
"""
from __future__ import annotations

import uuid

from app.db import SessionLocal
from app.models.entities import TagDict
from app.services.tag_service import TagService

ORG = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE = uuid.UUID("22222222-2222-2222-2222-222222222222")


def main() -> int:
    with SessionLocal() as session:
        industry = TagDict(org_id=ORG, site_id=SITE, code="industry", name="产业方向")
        capability = TagDict(org_id=ORG, site_id=SITE, code="capability", name="能力标签")
        session.add_all([industry, capability])
        session.flush()

        root = TagService.create(
            session, org_id=ORG, site_id=SITE, dict_id=industry.id, name="产业资源", sort_order=1
        )
        TagService.create(
            session, org_id=ORG, site_id=SITE, dict_id=industry.id, name="智能制造",
            parent_id=root.id, sort_order=2
        )
        TagService.create(
            session, org_id=ORG, site_id=SITE, dict_id=industry.id, name="国际交流",
            aliases=["guoji"], parent_id=root.id, sort_order=3
        )
        TagService.create(
            session, org_id=ORG, site_id=SITE, dict_id=capability.id, name="AI 营销", sort_order=4
        )
        session.commit()
    print("demo data seeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())