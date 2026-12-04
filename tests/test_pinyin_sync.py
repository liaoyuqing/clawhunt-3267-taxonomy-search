from __future__ import annotations

import uuid

from sqlalchemy import select, text

from app.domain.pinyin import compute
from app.models.entities import Tag
from app.services.tag_service import TagService
from tests.helpers import make_dict, make_tag


def test_compute_full_and_initials():
    full, initials = compute("国际交流")
    assert full == "guojijiaoliu"
    assert initials == "gjjl"
    # english mixed with chinese keeps latin run verbatim
    f2, i2 = compute("AI 营销")
    assert f2 == "aiyingxiao"
    assert i2 == "aiyx"


def test_ac3_rename_updates_pinyin_and_search(client, session):
    """AC3: after rename, search by new pinyin / new initials, not old ones."""
    d = make_dict(session, "industry", "产业方向")
    tag = make_tag(session, d, "国际交流", aliases=["guoji"])
    session.commit()

    before = client.get("/api/taxonomy/search", params={"q": "gjjl"})
    assert [i["name"] for i in before.json()["items"]][:1] == ["国际交流"]

    # rename through the single write path
    TagService.rename(session, tag, "国际合作")
    session.commit()

    row = session.get(Tag, tag.id)
    session.refresh(row)
    assert row.pinyin_full == "guojihezuo"
    assert row.pinyin_initials == "gjhz"

    new_init = client.get("/api/taxonomy/search", params={"q": "gjhz"})
    assert [i["name"] for i in new_init.json()["items"]][:1] == ["国际合作"]

    new_full = client.get("/api/taxonomy/search", params={"q": "guojihezuo"})
    assert [i["name"] for i in new_full.json()["items"]][:1] == ["国际合作"]

    old_init = client.get("/api/taxonomy/search", params={"q": "gjjl"})
    assert all(i["name"] != "国际合作" for i in old_init.json()["items"])


def test_ac3_event_hook_catches_direct_orm_update(client, session):
    """AC3 (safety net): a rename that bypasses TagService still refreshes pinyin."""
    d = make_dict(session, "industry", "产业方向")
    tag = make_tag(session, d, "国际交流")
    session.commit()

    # mutate the ORM object directly, no service call
    tag.name = "国际合作"
    session.add(tag)
    session.commit()

    refreshed = session.get(Tag, tag.id)
    session.refresh(refreshed)
    assert refreshed.pinyin_initials == "gjhz"
    assert refreshed.pinyin_full == "guojihezuo"


def test_ac3_import_leaves_no_empty_pinyin(session):
    """AC3: bulk import goes through the same hook, no empty pinyin rows."""
    d = make_dict(session, "industry", "产业方向")
    rows = [
        {"dict_id": d.id, "name": "智能制造"},
        {"dict_id": d.id, "name": "数字经济"},
        {"dict_id": d.id, "name": "AI 营销"},
    ]
    TagService.import_many(session, rows, org_id=uuid.UUID(int=1), site_id=uuid.UUID(int=2))
    session.commit()
    empty = session.execute(
        text("SELECT count(*) FROM tag WHERE pinyin_initials = '' AND deleted_at IS NULL")
    ).scalar_one()
    assert empty == 0


def test_ac3_rename_keeps_alias_search_working(client, session):
    """After rename, the preserved alias still matches."""
    d = make_dict(session, "industry", "产业方向")
    tag = make_tag(session, d, "国际交流", aliases=["guoji"])
    session.commit()
    TagService.rename(session, tag, "国际合作")
    session.commit()
    resp = client.get("/api/taxonomy/search", params={"q": "guoji"})
    assert [i["name"] for i in resp.json()["items"]][:1] == ["国际合作"]