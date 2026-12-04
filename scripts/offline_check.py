# Offline, deterministic self-check for the taxonomy search delivery.
# Runs with no database: it validates the write-time pinyin layer, mirrors
# the SQL ranking rules over a fixed fixture, and statically checks that the
# search SQL keeps every user value in bound parameters.
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.domain.pinyin import ALIAS_SEPARATOR, alias_pinyin, compute  # noqa: E402

FAILURES = []


def check(name, ok, detail=""):
    status = "OK  " if ok else "FAIL"
    suffix = ": " + detail if detail else ""
    print("[" + status + "] " + name + suffix)
    if not ok:
        FAILURES.append(name)


def test_pinyin_layer():
    full, initials = compute("国际交流")
    check("compute_full_pinyin", full == "guojijiaoliu", full)
    check("compute_initials", initials == "gjjl", initials)
    latin_full, latin_initials = compute("AI 营销")
    check("compute_latin_lowercased", latin_full == "aiyingxiao" and latin_initials == "aiyx",
          latin_full + "/" + latin_initials)
    check("compute_empty_text", compute("") == ("", ""), "empty string yields empty pair")
    blob = alias_pinyin(["全球联动", "AI 营销"])
    tokens = blob.split(ALIAS_SEPARATOR)
    check("alias_tokens_one_per_line", len(tokens) == 4, str(tokens))
    check("alias_token_content", tokens[0] == "quanqiuliandong" and tokens[1] == "qqld", str(tokens))
    check("alias_tokens_deduplicated", alias_pinyin(["a", "a"]) == alias_pinyin(["a"]))
    check("stored_pinyin_is_lower_case",
          all(t == t.lower() for t in [full, initials, latin_full, latin_initials] + tokens),
          "storage layer normalises to lower case")


def _name_rank(name, ql):
    value = name.lower()
    if value == ql:
        return 0
    if value.startswith(ql):
        return 1
    if ql in value:
        return 2
    return 9


def _alias_rank(aliases, aliases_pinyin, ql, qc):
    lowered = [a.lower() for a in aliases]
    if any(a == ql for a in lowered):
        return 0
    if any(a.startswith(ql) for a in lowered):
        return 1
    if any(ql in a for a in lowered):
        return 2
    tokens = [t for t in aliases_pinyin.split(ALIAS_SEPARATOR) if t]
    if any(t == qc for t in tokens):
        return 0
    if any(t.startswith(qc) for t in tokens):
        return 1
    if qc and qc in aliases_pinyin:
        return 2
    return 9


def _pinyin_rank(column, qc):
    if not qc:
        return 9
    if column == qc:
        return 0
    if column.startswith(qc):
        return 1
    if qc in column:
        return 2
    return 9


def _rank(tag, ql, qc):
    return min([
        _name_rank(tag["name"], ql),
        _alias_rank(tag["aliases"], tag["aliases_pinyin"], ql, qc),
        _pinyin_rank(tag["pinyin_full"], qc),
        _pinyin_rank(tag["pinyin_initials"], qc),
    ])


def _ordered(tags, ql, qc):
    scored = []
    for tag in tags:
        scored.append((_rank(tag, ql, qc), len(tag["name"]), tag["sort_order"], tag["id"], tag["name"]))
    scored.sort()
    return [row[-1] for row in scored]


def _fixture():
    rows = [("国际", []), ("国际交流", []), ("国际交流中心", []), ("大全球联动区", []), ("全球联动", ["全球联动"])]
    out = []
    for index, pair in enumerate(rows):
        name, aliases = pair[0], pair[1]
        full, initials = compute(name)
        out.append({
            "id": "tag-" + str(index).zfill(2),
            "name": name,
            "aliases": aliases,
            "pinyin_full": full,
            "pinyin_initials": initials,
            "aliases_pinyin": alias_pinyin(aliases),
            "sort_order": index,
        })
    return out


def test_ordering_contract():
    tags = _fixture()
    order = _ordered(tags, "国际", "")
    check("ac2_exact_before_prefix", order[0] == "国际", str(order))
    check("ac2_prefix_before_contains", order.index("国际交流") < order.index("大全球联动区"), str(order))
    check("ac2_shorter_name_first", order.index("国际交流") < order.index("国际交流中心"), str(order))
    alias_order = _ordered(tags, "", "qqld")
    check("ac1_alias_initials_exact_first", alias_order[0] == "全球联动", str(alias_order))
    check("ac1_alias_exact_before_contains",
          alias_order.index("全球联动") < alias_order.index("大全球联动区"),
          str(alias_order))


def test_search_sql_is_static_and_bound():
    source = (ROOT / "app" / "services" / "taxonomy_search.py").read_text(encoding="utf-8")
    marker = "_SQL = " + chr(34) * 3
    start = source.find(marker)
    end = source.find(chr(34) * 3, start + len(marker))
    check("sql_block_found", start >= 0 and end > start)
    if start < 0 or end <= start:
        return
    sql = source[start:end]
    check("sql_defines_match_rank", "LEAST(" in sql and "AS match_rank" in sql)
    check("sql_orders_by_match_rank", "ORDER BY match_rank" in sql)
    check("sql_select_exposes_match_rank", "SELECT id, name" in sql and "AS match_rank" in sql)
    check("sql_no_string_interpolation", "_SQL %" not in source and "_SQL.format" not in source,
          "no percent or format applied to the SQL template")
    used = set(re.findall("(?<![:\\w]):([A-Za-z_]+)", sql))
    bound = set(re.findall(chr(34) + "([A-Za-z_]+)" + chr(34) + chr(92) + "s*:", source))
    bound |= set(re.findall(chr(39) + "([A-Za-z_]+)" + chr(39) + chr(92) + "s*:", source))
    missing = sorted(used - bound)
    check("every_sql_parameter_is_bound", not missing, str(missing))
    like_count = len(re.findall("LIKE", sql))
    escape_count = len(re.findall("ESCAPE", sql))
    check("every_like_declares_escape", like_count == escape_count, "like=" + str(like_count) + " escape=" + str(escape_count))
    check("tenant_predicate_present", "t.org_id = :org_id" in sql and "t.site_id = :site_id" in sql)
    check("soft_delete_predicate_present", "t.deleted_at IS NULL" in sql)


def main():
    test_pinyin_layer()
    test_ordering_contract()
    test_search_sql_is_static_and_bound()
    print("CHECKS_FAILED=" + str(len(FAILURES)))
    if FAILURES:
        print("SELF-CHECK FAILED: " + ", ".join(FAILURES))
        return 1
    print("SELF-CHECK PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())