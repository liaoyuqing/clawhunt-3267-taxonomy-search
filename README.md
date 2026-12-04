# Taxonomy Search Module (tag search by name, alias and pinyin initials)

A standalone FastAPI + SQLAlchemy 2 service that implements
`GET /api/taxonomy/search?q=&dict=`: match tags by **name**, **alias**,
**full pinyin** and **pinyin initials**, return the first 20 rows ordered by
**exact -> prefix -> contains**, each row carrying its *dictionary* and its
*full tree path*. Pinyin is pre-computed and stored at save time (pypinyin),
and a rename refreshes the stored index through the same write path. Every
query is tenant-scoped by the `X-Org-Id` / `X-Site-Id` headers.

## Tech stack

- Python 3.11+
- FastAPI, SQLAlchemy 2, Alembic
- PostgreSQL 16 with pgvector available (only the standard tables are used here)
- pypinyin (MIT) for pinyin pre-computation

## Layout

```
app/
  api/taxonomy.py            GET /api/taxonomy/search route
  domain/pinyin.py           compute(name) -> (pinyin_full, pinyin_initials)
  models/entities.py         TagDict, Tag ORM models (UUID / org_id / site_id / soft delete)
  services/tag_sync.py       shared derived-column recompute + SQLAlchemy events
  services/tag_service.py    single write path: create / rename / save / import
  services/taxonomy_search.py SQL ranking across name / alias / pinyin columns
  ports/taxonomy_feed.py     Protocol for the dictionary-centre integration point
migrations/                  Alembic migrations (0001 schema, 0002 pinyin + backfill)
tests/                       pytest suite (AC1 / AC2 / AC3)
```

## Tenancy (required headers)

The endpoint is multi-tenant. Every request **must** send both headers:

- `X-Org-Id` - the caller's organisation UUID
- `X-Site-Id` - the caller's site UUID

Both the tag row and its owning dictionary are filtered by `org_id` and
`site_id`, so a caller can never see another tenant's labels even when two
tenants share a tag name and its initials. A missing, blank or non-UUID header
is rejected with `422`, not silently widened to "all tenants".

## Configuration

All settings come from environment variables (no secrets in the repo):

- `DATABASE_URL` - SQLAlchemy URL, e.g. `postgresql+psycopg://<user>:<password>@<host>:<port>/<db>`
- `REDIS_URL` - optional, reserved for later caching
- `TAXONOMY_SEARCH_LIMIT` - result cap, defaults to `20`

## Install

```
python -m pip install -r requirements.txt
```

## Run the service

```
export DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<db>
python -m alembic upgrade head
python -m app.tools.seed_demo      # optional fictional demo data
uvicorn app.main:app --host <bind> --port <port>
```

Then:

```
curl -H "X-Org-Id: <org-uuid>" -H "X-Site-Id: <site-uuid>" \
     "http://<host>:<port>/api/taxonomy/search?q=gj"
curl -H "X-Org-Id: <org-uuid>" -H "X-Site-Id: <site-uuid>" \
     "http://<host>:<port>/api/taxonomy/search?q=guojijiaoliu&dict=industry"
```

Expected shape:

```json
{
  "items": [
    {"id": "<uuid>", "name": "国际交流", "dict": {"code": "industry", "name": "产业方向"},
     "path": "产业资源/国际交流", "matched_by": "pinyin_initials"}
  ],
  "total": 1,
  "degraded": false
}
```

## Tests

Tests run against a real PostgreSQL 16 database. Point `DATABASE_URL` at a
disposable test database; each test creates and drops its own schema.

```
export DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<db>
python -m pytest -q
```

Expected: all tests pass. The three acceptance criteria map to:

| AC | Test file / function |
| --- | --- |
| AC1 initials / full pinyin / alias search | `tests/test_taxonomy_search.py::test_ac1_initials_and_full_pinyin_and_alias_match` (parametrised: `gj`, `GJ`, `guojijiaoliu`, alias `guoji`) |
| AC1 any alias, not just the first, matches by pinyin | `tests/test_taxonomy_search.py::test_ac1_second_alias_matches_by_pinyin` |
| AC1 result carries dict + full path | `tests/test_taxonomy_search.py::test_ac1_result_carries_dict_and_full_path` |
| AC1 blank query rejected | `tests/test_taxonomy_search.py::test_ac1_blank_query_is_rejected` |
| AC2 exact before prefix ordering | `tests/test_taxonomy_search.py::test_ac2_exact_match_ranks_before_prefix` |
| AC2 result cap is 20 | `tests/test_taxonomy_search.py::test_ac2_limit_is_twenty` |
| `dict` filter scopes results | `tests/test_taxonomy_search.py::test_dict_filter_scopes_results` |
| Tenant isolation (no cross-tenant rows) | `tests/test_taxonomy_search.py::test_search_is_scoped_to_tenant` |
| Missing / malformed tenant header -> 422 | `tests/test_taxonomy_search.py::test_missing_tenant_header_is_rejected`, `test_malformed_tenant_header_is_rejected` |
| AC3 rename keeps pinyin index in sync | `tests/test_pinyin_sync.py::test_ac3_rename_updates_pinyin_and_search` |
| AC3 direct ORM update still refreshes | `tests/test_pinyin_sync.py::test_ac3_event_hook_catches_direct_orm_update` |
| AC3 bulk import leaves no empty pinyin | `tests/test_pinyin_sync.py::test_ac3_import_leaves_no_empty_pinyin` |
| AC3 rename keeps alias search working | `tests/test_pinyin_sync.py::test_ac3_rename_keeps_alias_search_working` |
| Backfill equals runtime `compute()` | `tests/test_backfill_consistency.py::test_backfill_matches_runtime_compute` |
| Pinyin / alias-blob primitives | `tests/test_pinyin_sync.py::test_compute_full_and_initials`, `test_alias_pinyin_is_one_token_per_line` |

If `DATABASE_URL` is not set the database-backed tests are skipped with an
explicit message rather than silently passing.

## Pinyin rules

- `pinyin_full`: all syllables joined, lower-case, letters/digits only, e.g.
  `guojijiaoliu`.
- `pinyin_initials`: first letter of every syllable, e.g. `gjjl`. Latin runs
  are kept, so `AI 营销` -> `aiyingxiao` / `aiyx`.
- Polyphonic characters use pypinyin default (most common) reading; a
  less-common reading can be added to `aliases` and is searched with the same
  weight as the main name.
- The alias pinyin blob (`aliases_pinyin`) stores **one token per line**: each
  alias contributes its full pinyin and its initials as two newline-separated
  tokens. Alias exact / prefix ranking is judged on those line boundaries, so
  the second (and later) alias matches at exact/prefix rank, not only contains.
- The migration backfill imports `app.domain.pinyin.compute` / `alias_pinyin`
  directly, so the stored format cannot drift from the runtime write path.

## Rename keeps the index in sync

`TagService.rename()` recomputes and persists the pinyin columns in the same
transaction. As a safety net, SQLAlchemy `before_update` / `before_insert`
events on `Tag` recompute the same columns for any ORM write that bypasses the
service. A rename therefore cannot leave a stale pinyin index behind.

## Integration points (other tickets)

The dictionary tree and materialised path are owned by the dictionary/tag
centre ticket. `app/ports/taxonomy_feed.py` declares a `TaxonomyFeed` Protocol
(`list_dicts`, `list_tags`) that this module consumes; `app/ports/local_seed.py`
is the local stub used until that service is delivered. Replace the feed
instance where the dict/tag rows are loaded to switch to the real service; the
field mapping is documented in the Protocol docstrings. Path is materialised at
write time from `parent_id`, so no recursive query is needed at search time.

## Notes

- Soft delete: every search filters `deleted_at IS NULL`.
- Tenancy: every query also filters `org_id` / `site_id` from the request headers.
- `dict` filter is optional and tolerates an empty value (cross-dictionary search).
- Business tables carry `id(UUID)`, `org_id`, `site_id`, `created_at`,
  `created_by`, `updated_at`, `deleted_at`.