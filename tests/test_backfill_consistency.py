"""Prove the alembic backfill and the runtime compute() agree exactly.

The migration used to re-implement pinyin with raw lazy_pinyin, which kept
spaces and punctuation and therefore drifted from app.domain.pinyin.compute().
This test drives the real migration helper (0002_tag_pinyin._backfill_with)
over a scratch schema and compares every stored column to compute() output.
"""
from __future__ import annotations

import importlib.util
import pathlib

from sqlalchemy import text

from app.domain.pinyin import alias_pinyin, compute

_MIG = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0002_tag_pinyin.py"


def _load_migration():
    spec = importlib.util.spec_from_file_location("mig_0002_tag_pinyin", _MIG)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_backfill_matches_runtime_compute(engine):
    mig = _load_migration()
    samples = [
        ("AI 营销", ["人工智能", "ai ying xiao"]),
        ("2026 招商", ["zhaoshang", "2026 招商计划"]),
        ("国际交流", ["guoji", "全球联动"]),
        ("智能制造", []),
    ]
    with engine.begin() as conn:
        dict_id = conn.execute(
            text(
                "INSERT INTO tag_dict (org_id, site_id, code, name) "
                "VALUES (gen_random_uuid(), gen_random_uuid(), 'industry', '产业方向') RETURNING id"
            )
        ).scalar_one()
        for name, aliases in samples:
            conn.execute(
                text(
                    "INSERT INTO tag (org_id, site_id, dict_id, name, aliases) "
                    "VALUES (gen_random_uuid(), gen_random_uuid(), :d, :n, :a)"
                ),
                {"d": dict_id, "n": name, "a": aliases},
            )
        # sanity: nothing derived yet
        blank = conn.execute(text("SELECT count(*) FROM tag WHERE pinyin_full = ''")).scalar_one()
        assert blank == len(samples)

        mig._backfill_with(conn)

        rows = conn.execute(text("SELECT name, aliases, pinyin_full, pinyin_initials, aliases_pinyin FROM tag")).fetchall()

    assert len(rows) == len(samples)
    for name, aliases, pf, pi, ap in rows:
        exp_full, exp_init = compute(name)
        assert pf == exp_full, f"{name}: pinyin_full {pf!r} != {exp_full!r}"
        assert pi == exp_init, f"{name}: pinyin_initials {pi!r} != {exp_init!r}"
        assert ap == alias_pinyin(list(aliases or [])), f"{name}: aliases_pinyin {ap!r} != {alias_pinyin(aliases)!r}"
        # the whole point: no whitespace survives in any token
        for token in (pf, pi):
            assert token == "".join(ch for ch in token if ch.isalnum()), (name, token)
