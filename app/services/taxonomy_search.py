"""Ranked tag search across name, aliases, pinyin and pinyin initials.

Ranking happens entirely in SQL (proposal AC2): 0 = exact, 1 = prefix,
2 = contains, computed per dimension, then LEAST() takes the best dimension.
Ordering is match_rank, length(name), sort_order, id -- never re-sorted in
Python after LIMIT, which would let an exact match fall off page one.

Every query is tenant-scoped: the caller must pass org_id and site_id, and
both the tag row and its owning dictionary are constrained, so one tenant can
never see another tenant's labels.

aliases_pinyin stores one token per line (see app/domain/pinyin.alias_pinyin),
so exact / prefix alias checks are done on line boundaries by folding the
newlines to '|' and wrapping the blob in the same character -- a delimiter
that can never occur inside a token (tokens keep only alphanumerics).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _compact(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())


@dataclass
class SearchHit:
    id: str
    name: str
    dict_code: str
    dict_name: str
    path: str
    matched_by: str


@dataclass
class SearchResult:
    items: list[SearchHit]
    total: int


_SQL = """
WITH ranked AS (
  SELECT t.id            AS id,
         t.name          AS name,
         t.path          AS path,
         t.sort_order    AS sort_order,
         d.code          AS dict_code,
         d.name          AS dict_name,
         CASE WHEN lower(t.name) = :ql THEN 0
              WHEN lower(t.name) LIKE :ql_pref ESCAPE '\\' THEN 1
              WHEN lower(t.name) LIKE :ql_cont ESCAPE '\\' THEN 2
              ELSE 9 END AS name_rank,
         CASE
              WHEN EXISTS (SELECT 1 FROM unnest(t.aliases) a WHERE lower(a) = :ql) THEN 0
              WHEN EXISTS (SELECT 1 FROM unnest(t.aliases) a WHERE lower(a) LIKE :ql_pref ESCAPE '\\') THEN 1
              WHEN EXISTS (SELECT 1 FROM unnest(t.aliases) a WHERE lower(a) LIKE :ql_cont ESCAPE '\\') THEN 2
              WHEN ('|' || replace(t.aliases_pinyin, chr(10), '|') || '|') LIKE :ap_exact ESCAPE '\\' THEN 0
              WHEN ('|' || replace(t.aliases_pinyin, chr(10), '|') || '|') LIKE :ap_pref ESCAPE '\\' THEN 1
              WHEN t.aliases_pinyin LIKE :qc_cont ESCAPE '\\' THEN 2
              ELSE 9 END AS alias_rank,
         CASE WHEN CAST(:qc AS text) <> '' AND t.pinyin_full = :qc THEN 0
              WHEN CAST(:qc AS text) <> '' AND t.pinyin_full LIKE :qc_pref ESCAPE '\\' THEN 1
              WHEN CAST(:qc AS text) <> '' AND t.pinyin_full LIKE :qc_cont ESCAPE '\\' THEN 2
              ELSE 9 END AS pf_rank,
         CASE WHEN CAST(:qc AS text) <> '' AND t.pinyin_initials = :qc THEN 0
              WHEN CAST(:qc AS text) <> '' AND t.pinyin_initials LIKE :qc_pref ESCAPE '\\' THEN 1
              WHEN CAST(:qc AS text) <> '' AND t.pinyin_initials LIKE :qc_cont ESCAPE '\\' THEN 2
              ELSE 9 END AS pi_rank
  FROM tag t
  JOIN tag_dict d ON d.id = t.dict_id AND d.org_id = :org_id AND d.site_id = :site_id
  WHERE t.deleted_at IS NULL
    AND t.org_id = :org_id
    AND t.site_id = :site_id
    AND (CAST(:dict_code AS text) IS NULL OR d.code = CAST(:dict_code AS text))
    AND (
      lower(t.name) LIKE :ql_cont ESCAPE '\\'
      OR EXISTS (SELECT 1 FROM unnest(t.aliases) a WHERE lower(a) LIKE :ql_cont ESCAPE '\\')
      OR (CAST(:qc AS text) <> '' AND (
            t.pinyin_full LIKE :qc_cont ESCAPE '\\'
            OR t.pinyin_initials LIKE :qc_cont ESCAPE '\\'
            OR t.aliases_pinyin LIKE :qc_cont ESCAPE '\\'))
    )
)
SELECT id, name, dict_code, dict_name, path, sort_order,
       LEAST(name_rank, alias_rank, pf_rank, pi_rank) AS match_rank,
       CASE
         WHEN name_rank = LEAST(name_rank, alias_rank, pf_rank, pi_rank) THEN 'name'
         WHEN alias_rank = LEAST(name_rank, alias_rank, pf_rank, pi_rank) THEN 'alias'
         WHEN pf_rank = LEAST(name_rank, alias_rank, pf_rank, pi_rank) THEN 'pinyin_full'
         ELSE 'pinyin_initials' END AS matched_by,
       COUNT(*) OVER () AS total_matches
FROM ranked
WHERE LEAST(name_rank, alias_rank, pf_rank, pi_rank) < 9
ORDER BY match_rank ASC, length(name) ASC, sort_order ASC, id ASC
LIMIT :lim
"""


def search_tags(
    session: Session,
    q: str,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    dict_code: str | None = None,
    limit: int = 20,
) -> SearchResult:
    raw = (q or "").strip()
    if raw == "":
        return SearchResult(items=[], total=0)
    ql = raw.lower()
    qc = _compact(raw)
    esc_ql = _escape_like(ql)
    esc_qc = _escape_like(qc)

    params = {
        "ql": ql,
        "ql_pref": esc_ql + "%",
        "ql_cont": "%" + esc_ql + "%",
        "qc": qc,
        "qc_pref": esc_qc + "%",
        "qc_cont": "%" + esc_qc + "%",
        "ap_exact": "%|" + esc_qc + "|%",
        "ap_pref": "%|" + esc_qc + "%",
        "dict_code": dict_code,
        "org_id": str(org_id),
        "site_id": str(site_id),
        "lim": limit,
    }
    rows = session.execute(text(_SQL), params).mappings().all()
    items = [
        SearchHit(
            id=str(row["id"]),
            name=row["name"],
            dict_code=row["dict_code"],
            dict_name=row["dict_name"],
            path=row["path"],
            matched_by=row["matched_by"],
        )
        for row in rows
    ]
    total = int(rows[0]["total_matches"]) if rows else 0
    return SearchResult(items=items, total=total)
