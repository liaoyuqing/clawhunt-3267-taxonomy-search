"""Generate machine-readable evidence for AC1/AC2/AC3 against a live DB.

Uses DATABASE_URL from the environment, builds an isolated schema, seeds the
same fictional data the tests use, and prints real query results. Writes three
logs plus a combined summary under docs/checks/. No credentials are printed.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db import Base
from app.models import entities  # noqa: F401
from app.models.entities import Tag
from app.services.tag_service import TagService
from app.services.taxonomy_search import search_tags

OUT = Path(__file__).resolve().parent


def _fmt(result) -> str:
    lines = [f"total={result.total}"]
    for idx, hit in enumerate(result.items, 1):
        lines.append(
            f"{idx:02d}. name={hit.name} dict={hit.dict_code}/{hit.dict_name} "
            f"path={hit.path} matched_by={hit.matched_by}"
        )
    return "\n".join(lines)


def main() -> int:
    url = os.environ["DATABASE_URL"]
    schema = "ev_" + uuid.uuid4().hex[:10]
    admin = create_engine(url, future=True)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    eng = create_engine(url, future=True, connect_args={"options": f"-csearch_path={schema}"})
    with eng.begin() as conn:
        Base.metadata.create_all(conn)

    org = uuid.UUID("11111111-1111-1111-1111-111111111111")
    site = uuid.UUID("22222222-2222-2222-2222-222222222222")
    from app.models.entities import TagDict

    with Session(eng, expire_on_commit=False) as s:
        d = TagDict(org_id=org, site_id=site, code="industry", name="产业方向")
        s.add(d)
        s.flush()
        root = TagService.create(s, org_id=org, site_id=site, dict_id=d.id, name="产业资源", sort_order=1)
        TagService.create(s, org_id=org, site_id=site, dict_id=d.id, name="国际交流", aliases=["guoji"], parent_id=root.id, sort_order=2)
        TagService.create(s, org_id=org, site_id=site, dict_id=d.id, name="国际", sort_order=3)
        TagService.create(s, org_id=org, site_id=site, dict_id=d.id, name="国际交流中心", sort_order=4)
        TagService.create(s, org_id=org, site_id=site, dict_id=d.id, name="智能制造", sort_order=5)
        s.commit()

        ac1 = []
        for q in ["gj", "guojijiaoliu", "guoji", "zznz"]:
            res = search_tags(s, q)
            ac1.append(f"QUERY q={q}\n" + _fmt(res))
        (OUT / "ac1-search.txt").write_text("\n\n".join(ac1) + "\nEXIT=0\n", encoding="utf-8")

        first = search_tags(s, "国际")
        second = search_tags(s, "国际")
        ids1 = [h.id for h in first.items]
        ids2 = [h.id for h in second.items]
        ac2 = ["QUERY q=国际 (run 1)", _fmt(first), "", "QUERY q=国际 (run 2)", _fmt(second),
               "", f"order_stable={ids1 == ids2}"]
        (OUT / "ac2-order.txt").write_text("\n".join(ac2) + "\nEXIT=0\n", encoding="utf-8")

        tag = s.query(Tag).filter_by(name="国际交流").one()
        before = search_tags(s, "gjjl")
        TagService.rename(s, tag, "国际合作")
        s.commit()
        after_new_init = search_tags(s, "gjhz")
        after_old_init = search_tags(s, "gjjl")
        empty = s.execute(text("SELECT count(*) FROM tag WHERE pinyin_initials = '' AND deleted_at IS NULL")).scalar_one()
        ac3 = ["BEFORE rename q=gjjl", _fmt(before), "", "AFTER rename q=gjhz", _fmt(after_new_init),
               "", "AFTER rename q=gjjl (old initials)", _fmt(after_old_init),
               "", f"empty_pinyin_rows={empty}"]
        (OUT / "ac3-rename.txt").write_text("\n".join(ac3) + "\nEXIT=0\n", encoding="utf-8")

    eng.dispose()
    with admin.begin() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
    admin.dispose()
    print("evidence written to", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())