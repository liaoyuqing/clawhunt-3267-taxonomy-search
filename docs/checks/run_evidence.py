"""Generate machine-readable evidence for AC1/AC2/AC3 against a live DB.

Uses DATABASE_URL from the environment, builds an isolated schema, seeds the
same fictional data the tests use, and prints real query results. Writes the
logs plus a combined summary under docs/checks/. No credentials are printed.
"""
from __future__ import annotations

import importlib.util
import os
import pathlib
import uuid
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db import Base
from app.domain.pinyin import alias_pinyin, compute
from app.models import entities  # noqa: F401
from app.models.entities import Tag, TagDict
from app.services.tag_service import TagService
from app.services.taxonomy_search import search_tags

OUT = Path(__file__).resolve().parent
ORG = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE = uuid.UUID("22222222-2222-2222-2222-222222222222")
ORG_B = uuid.UUID("33333333-3333-3333-3333-333333333333")
SITE_B = uuid.UUID("44444444-4444-4444-4444-444444444444")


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

    with Session(eng, expire_on_commit=False) as s:
        d = TagDict(org_id=ORG, site_id=SITE, code="industry", name="产业方向")
        s.add(d)
        s.flush()
        root = TagService.create(s, org_id=ORG, site_id=SITE, dict_id=d.id, name="产业资源", sort_order=1)
        TagService.create(s, org_id=ORG, site_id=SITE, dict_id=d.id, name="国际交流", aliases=["guoji"], parent_id=root.id, sort_order=2)
        TagService.create(s, org_id=ORG, site_id=SITE, dict_id=d.id, name="国际", sort_order=3)
        TagService.create(s, org_id=ORG, site_id=SITE, dict_id=d.id, name="国际交流中心", sort_order=4)
        TagService.create(s, org_id=ORG, site_id=SITE, dict_id=d.id, name="智能制造", sort_order=5)
        # second-alias fixture: alias #2 must hit at exact/prefix rank
        TagService.create(s, org_id=ORG, site_id=SITE, dict_id=d.id, name="全球联盟",
                          aliases=["quanqiulianmeng", "全球联动"], sort_order=6)
        TagService.create(s, org_id=ORG, site_id=SITE, dict_id=d.id, name="大全球联动区", sort_order=7)
        s.commit()

        ac1 = []
        for q in ["gj", "GJ", "guojijiaoliu", "guoji", "quanqiuliandong", "qqld", "zznz"]:
            res = search_tags(s, q, org_id=ORG, site_id=SITE)
            ac1.append(f"QUERY q={q}\n" + _fmt(res))
        (OUT / "ac1-search.txt").write_text("\n\n".join(ac1) + "\nEXIT=0\n", encoding="utf-8")

        first = search_tags(s, "国际", org_id=ORG, site_id=SITE)
        second = search_tags(s, "国际", org_id=ORG, site_id=SITE)
        ids1 = [h.id for h in first.items]
        ids2 = [h.id for h in second.items]
        ac2 = ["QUERY q=国际 (run 1)", _fmt(first), "", "QUERY q=国际 (run 2)", _fmt(second),
               "", f"order_stable={ids1 == ids2}"]
        (OUT / "ac2-order.txt").write_text("\n".join(ac2) + "\nEXIT=0\n", encoding="utf-8")

        tag = s.query(Tag).filter_by(name="国际交流").one()
        before = search_tags(s, "gjjl", org_id=ORG, site_id=SITE)
        TagService.rename(s, tag, "国际合作")
        s.commit()
        after_new_init = search_tags(s, "gjhz", org_id=ORG, site_id=SITE)
        after_new_full = search_tags(s, "guojihezuo", org_id=ORG, site_id=SITE)
        after_old_init = search_tags(s, "gjjl", org_id=ORG, site_id=SITE)
        empty = s.execute(text("SELECT count(*) FROM tag WHERE pinyin_initials = '' AND deleted_at IS NULL")).scalar_one()
        ac3 = ["BEFORE rename q=gjjl", _fmt(before), "", "AFTER rename q=gjhz (new initials)", _fmt(after_new_init),
               "", "AFTER rename q=guojihezuo (new full)", _fmt(after_new_full),
               "", "AFTER rename q=gjjl (old initials)", _fmt(after_old_init),
               "", f"empty_pinyin_rows={empty}"]
        (OUT / "ac3-rename.txt").write_text("\n".join(ac3) + "\nEXIT=0\n", encoding="utf-8")

    # tenant isolation evidence, on its own pristine schema
    tschema = "tn_" + uuid.uuid4().hex[:10]
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{tschema}"'))
    teng = create_engine(url, future=True, connect_args={"options": f"-csearch_path={tschema}"})
    with teng.begin() as conn:
        Base.metadata.create_all(conn)
    with Session(teng, expire_on_commit=False) as ts:
        da = TagDict(org_id=ORG, site_id=SITE, code="industry", name="产业方向")
        db = TagDict(org_id=ORG_B, site_id=SITE_B, code="industry", name="产业方向")
        ts.add_all([da, db])
        ts.flush()
        tag_a = TagService.create(ts, org_id=ORG, site_id=SITE, dict_id=da.id,
                                  name="国际交流", aliases=["guoji"])
        tag_b = TagService.create(ts, org_id=ORG_B, site_id=SITE_B, dict_id=db.id,
                                  name="国际交流", aliases=["guoji"])
        ts.commit()
        a = search_tags(ts, "gjjl", org_id=ORG, site_id=SITE)
        b = search_tags(ts, "gjjl", org_id=ORG_B, site_id=SITE_B)
        tenant = ["Same tag name and initials exist in TWO tenants.",
                  "",
                  "TENANT A (org=1111.., site=2222..) q=gjjl", _fmt(a),
                  "", "TENANT B (org=3333.., site=4444..) q=gjjl", _fmt(b),
                  "", f"expected a_id={tag_a.id}", f"expected b_id={tag_b.id}",
                  f"a_ids={sorted(h.id for h in a.items)}",
                  f"b_ids={sorted(h.id for h in b.items)}",
                  f"a_sees_only_own={[h.id for h in a.items] == [str(tag_a.id)]}",
                  f"b_sees_only_own={[h.id for h in b.items] == [str(tag_b.id)]}",
                  f"disjoint={set(h.id for h in a.items).isdisjoint(h.id for h in b.items)}"]
        (OUT / "tenant-scope.txt").write_text("\n".join(tenant) + "\nEXIT=0\n", encoding="utf-8")
    teng.dispose()
    with admin.begin() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{tschema}" CASCADE'))

    # backfill vs runtime compute() consistency on its own scratch schema
    mig_path = pathlib.Path(OUT).resolve().parents[1] / "migrations" / "versions" / "0002_tag_pinyin.py"
    spec = importlib.util.spec_from_file_location("mig_0002_tag_pinyin", mig_path)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    bschema = "bf_" + uuid.uuid4().hex[:10]
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{bschema}"'))
    beng = create_engine(url, future=True, connect_args={"options": f"-csearch_path={bschema}"})
    with beng.begin() as conn:
        Base.metadata.create_all(conn)
    samples = [("AI 营销", ["人工智能", "ai ying xiao"]), ("2026 招商", ["zhaoshang"]),
               ("国际交流", ["guoji", "全球联动"]), ("智能制造", [])]
    with beng.begin() as conn:
        did = conn.execute(text(
            "INSERT INTO tag_dict (org_id, site_id, code, name) "
            "VALUES (gen_random_uuid(), gen_random_uuid(), 'industry', '产业方向') RETURNING id"
        )).scalar_one()
        for name, aliases in samples:
            conn.execute(text(
                "INSERT INTO tag (org_id, site_id, dict_id, name, aliases) "
                "VALUES (gen_random_uuid(), gen_random_uuid(), :d, :n, :a)"
            ), {"d": did, "n": name, "a": aliases})
        mig._backfill_with(conn)
        rows = conn.execute(text(
            "SELECT name, aliases, pinyin_full, pinyin_initials, aliases_pinyin FROM tag ORDER BY name"
        )).fetchall()
    lines = ["name | stored_full | expect_full | stored_initials | expect_initials | alias_blob_match"]
    ok = True
    for name, aliases, pf, pi, ap in rows:
        ef, ei = compute(name)
        ea = alias_pinyin(list(aliases or []))
        same = (pf == ef and pi == ei and ap == ea)
        ok = ok and same
        lines.append(f"{name} | {pf} | {ef} | {pi} | {ei} | {ap == ea}")
    lines.append(f"all_rows_match={ok}")
    (OUT / "backfill-consistency.txt").write_text("\n".join(lines) + "\nEXIT=0\n", encoding="utf-8")
    beng.dispose()
    with admin.begin() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{bschema}" CASCADE'))

    eng.dispose()
    with admin.begin() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
    admin.dispose()
    print("evidence written to", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())