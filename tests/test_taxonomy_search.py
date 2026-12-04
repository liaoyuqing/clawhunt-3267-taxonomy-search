from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.helpers import ORG_B, SITE_B, TENANT_B_HEADERS, TENANT_HEADERS, make_dict, make_tag


@pytest.fixture()
def industry(session):
    d = make_dict(session, "industry", "产业方向")
    make_tag(session, d, "智能制造", sort_order=1)
    make_tag(session, d, "国际交流", aliases=["guoji"], sort_order=2)
    session.commit()
    return d


@pytest.mark.parametrize(
    "query,target",
    [
        ("gj", "国际交流"),           # initial-letters abbreviation
        ("GJ", "国际交流"),           # case insensitivity
        ("guojijiaoliu", "国际交流"),  # full pinyin
        ("guoji", "国际交流"),         # alias pinyin
    ],
)
def test_ac1_initials_and_full_pinyin_and_alias_match(client, industry, query, target):
    """AC1: a pinyin/alias fragment finds the matching tag."""
    resp = client.get("/api/taxonomy/search", params={"q": query}, headers=TENANT_HEADERS)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    names = [item["name"] for item in body["items"]]
    assert names, f"no result for q={query!r}"
    assert names[0] == target, f"q={query!r} top result {names[0]!r} != {target!r} ({names})"


def test_ac1_second_alias_matches_by_pinyin(client, session):
    """AC1: the SECOND alias also hits at exact/prefix rank via pinyin.

    Regression guard for the delimiter bug: aliases_pinyin stores one token
    per line, so an exact/prefix check on the line boundary must still fire
    for tokens that are not the very first one.
    """
    d = make_dict(session, "industry", "产业方向")
    # second alias "全球联动" -> full quanqiuliandong, initials qqld
    make_tag(session, d, "全球联盟", aliases=["quanqiulianmeng", "全球联动"], sort_order=5)
    # contains-only competitor: pinyin "daquanqiuliandongqu" contains the query
    make_tag(session, d, "大全球联动区", sort_order=9)
    session.commit()

    for query in ("quanqiuliandong", "qqld"):
        resp = client.get("/api/taxonomy/search", params={"q": query}, headers=TENANT_HEADERS)
        assert resp.status_code == 200, resp.text
        items = resp.json()["items"]
        top = items[0]
        assert top["name"] == "全球联盟", f"q={query!r} top={top['name']!r} ({[i['name'] for i in items]})"
        assert top["matched_by"] == "alias", f"q={query!r} matched_by={top['matched_by']!r}"
        # exact/prefix on the second alias must beat the contains-only row
        names = [i["name"] for i in items]
        assert names.index("全球联盟") < names.index("大全球联动区")

def test_ac1_alias_initials_prefix_matches(client, session):
    """AC1: an alias-initials PREFIX hits via the alias dimension (ap_pref).

    ap_exact is '%|<q>|%' while ap_pref is '%|<q>%' (one fewer trailing '|'),
    so a strict prefix of a token -- e.g. 'qq' of the token 'qqld' -- matches at
    rank 1 without matching exactly. The control row below owns the same
    full-pinyin alias but no 'qqld' token, so 'qq' must not reach it: this keeps
    the positive assertion from being trivially true.
    """
    d = make_dict(session, "industry", "产业方向")
    # second alias "全球联动" -> tokens quanqiuliandong, qqld
    make_tag(session, d, "全球联盟", aliases=["quanqiulianmeng", "全球联动"], sort_order=5)
    # control: full-pinyin alias only; nothing here can produce a "qq" token
    make_tag(session, d, "联动联盟", aliases=["quanqiulianmeng"], sort_order=9)
    session.commit()

    for query in ("qq", "quanqiulian"):
        resp = client.get("/api/taxonomy/search", params={"q": query}, headers=TENANT_HEADERS)
        assert resp.status_code == 200, resp.text
        items = resp.json()["items"]
        by_name = {i["name"]: i for i in items}
        assert "全球联盟" in by_name, f"q={query!r} missing; got {[i['name'] for i in items]}"
        assert by_name["全球联盟"]["matched_by"] == "alias", (
            f"q={query!r} matched_by={by_name['全球联盟']['matched_by']!r}"
        )

    # negative control: a full-pinyin alias alone must not satisfy q="qq"
    resp = client.get("/api/taxonomy/search", params={"q": "qq"}, headers=TENANT_HEADERS)
    names = [i["name"] for i in resp.json()["items"]]
    assert "联动联盟" not in names, names


def test_ac1_mid_token_fragment_does_not_match(client, session):
    """AC1 boundary: `%|<q>%` only matches at a token start, never mid-token.

    aliases_pinyin for "全球联盟" folds to
    "|quanqiulianmeng|quanqiuliandong|qqld|"; the pattern for q="nqi" is
    "%|nqi%" and that blob has no "|" right before "nqi", so nqi cannot enter
    the alias exact/prefix lanes. A row whose own pinyin starts with "nqi" is the
    positive control: it must rank above the mid-token hit, which can only be a
    contains match.
    """
    d = make_dict(session, "industry", "产业方向")
    make_tag(session, d, "全球联盟", aliases=["quanqiulianmeng", "全球联动"], sort_order=5)
    make_tag(session, d, "nqi 前缀行", sort_order=1)  # pinyin starts with "nqi"
    session.commit()

    # (1) a real token start does reach the alias lane
    resp = client.get("/api/taxonomy/search", params={"q": "qq"}, headers=TENANT_HEADERS)
    assert resp.status_code == 200, resp.text
    by_name = {i["name"]: i for i in resp.json()["items"]}
    assert by_name["全球联盟"]["matched_by"] == "alias"

    # (2) the folded blob itself: "%|nqi%" is false on a mid-token fragment
    folded = "|quanqiulianmeng|quanqiuliandong|qqld|"
    hit = session.execute(
        text("SELECT CAST(:b AS text) LIKE :p ESCAPE '\\'"),
        {"b": folded, "p": "%|nqi%"},
    ).scalar()
    assert hit is False, "mid-token fragment matched the alias-prefix pattern"

    # (3) end to end: any hit for nqi is a contains match, so the prefix row wins
    resp = client.get("/api/taxonomy/search", params={"q": "nqi"}, headers=TENANT_HEADERS)
    assert resp.status_code == 200, resp.text
    names = [i["name"] for i in resp.json()["items"]]
    if "全球联盟" in names:
        assert names.index("nqi 前缀行") < names.index("全球联盟"), names


def test_ac1_blank_query_is_rejected(client, industry):
    resp = client.get("/api/taxonomy/search", params={"q": "   "}, headers=TENANT_HEADERS)
    assert resp.status_code == 422


def test_ac1_result_carries_dict_and_full_path(client, session):
    """Every result carries its dictionary and the materialised tree path."""
    d = make_dict(session, "capability", "能力标签")
    root = make_tag(session, d, "产业资源")
    child = make_tag(session, d, "项目对接", parent_id=root.id)
    session.commit()
    resp = client.get("/api/taxonomy/search", params={"q": "项目"}, headers=TENANT_HEADERS)
    assert resp.status_code == 200
    items = {i["name"]: i for i in resp.json()["items"]}
    assert "项目对接" in items
    item = items["项目对接"]
    assert item["dict"] == {"code": "capability", "name": "能力标签"}
    assert item["path"] == "产业资源/项目对接"


def test_ac2_exact_match_ranks_before_prefix(client, session):
    """AC2: exact match before prefix before contains, stable across calls."""
    d = make_dict(session, "industry", "产业方向")
    make_tag(session, d, "国际", sort_order=3)
    make_tag(session, d, "国际交流", sort_order=1)
    make_tag(session, d, "国际交流中心", sort_order=2)
    # alias-exact must stay in rank 0 (not demoted because it came via alias)
    make_tag(session, d, "全球联动", aliases=["国际"], sort_order=9)
    session.commit()

    first = client.get("/api/taxonomy/search", params={"q": "国际"}, headers=TENANT_HEADERS)
    second = client.get("/api/taxonomy/search", params={"q": "国际"}, headers=TENANT_HEADERS)
    assert first.status_code == 200
    ids1 = [i["id"] for i in first.json()["items"]]
    ids2 = [i["id"] for i in second.json()["items"]]
    assert ids1 == ids2, "result order is not stable across identical calls"

    ranked = first.json()["items"]
    names = [i["name"] for i in ranked]
    rank = {n: idx for idx, n in enumerate(names)}
    # exact "国际" (rank 0) must precede prefix matches
    assert rank["国际"] < rank["国际交流"]
    assert rank["国际"] < rank["国际交流中心"]
    # alias-exact "全球联动" also rank 0, so it precedes prefix-only tags
    assert rank["全球联动"] < rank["国际交流"]
    # among prefix matches, shorter name first
    assert rank["国际交流"] < rank["国际交流中心"]
    # matched_by reported correctly
    by_name = {i["name"]: i for i in ranked}
    assert by_name["国际"]["matched_by"] == "name"
    assert by_name["全球联动"]["matched_by"] == "alias"


def test_ac2_limit_is_twenty(client, session):
    d = make_dict(session, "region", "区域")
    for i in range(30):
        make_tag(session, d, f"区域{i:02d}")
    session.commit()
    resp = client.get("/api/taxonomy/search", params={"q": "区域"}, headers=TENANT_HEADERS)
    body = resp.json()
    assert len(body["items"]) == 20
    assert body["total"] == 30


def test_dict_filter_scopes_results(client, session):
    d1 = make_dict(session, "industry", "产业方向")
    d2 = make_dict(session, "region", "区域")
    make_tag(session, d1, "智能物流")
    make_tag(session, d2, "智能园区")
    session.commit()
    resp = client.get(
        "/api/taxonomy/search",
        params={"q": "智能", "dict": "region"},
        headers=TENANT_HEADERS,
    )
    names = [i["name"] for i in resp.json()["items"]]
    assert names == ["智能园区"]


def test_search_is_scoped_to_tenant(client, session):
    """P0: two tenants share a name/initials but never see each other's rows."""
    d_a = make_dict(session, "industry", "产业方向")
    tag_a = make_tag(session, d_a, "国际交流", aliases=["guoji"])
    d_b = make_dict(session, "industry", "产业方向", org_id=ORG_B, site_id=SITE_B)
    tag_b = make_tag(session, d_b, "国际交流", aliases=["guoji"])
    session.commit()

    resp_a = client.get("/api/taxonomy/search", params={"q": "gjjl"}, headers=TENANT_HEADERS)
    assert resp_a.status_code == 200, resp_a.text
    items_a = resp_a.json()["items"]
    assert [i["name"] for i in items_a] == ["国际交流"]
    assert items_a[0]["id"] == str(tag_a.id)
    assert items_a[0]["id"] != str(tag_b.id)

    resp_b = client.get("/api/taxonomy/search", params={"q": "gjjl"}, headers=TENANT_B_HEADERS)
    items_b = resp_b.json()["items"]
    assert [i["id"] for i in items_b] == [str(tag_b.id)]


def test_missing_tenant_header_is_rejected(client, industry):
    resp = client.get("/api/taxonomy/search", params={"q": "国际"})
    assert resp.status_code == 422


def test_malformed_tenant_header_is_rejected(client, industry):
    bad = {"X-Org-Id": "not-a-uuid", "X-Site-Id": str(TENANT_HEADERS["X-Site-Id"])}
    resp = client.get("/api/taxonomy/search", params={"q": "国际"}, headers=bad)
    assert resp.status_code == 422