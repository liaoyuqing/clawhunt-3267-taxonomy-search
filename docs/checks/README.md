# Evidence logs

All logs here are produced by real local runs against a PostgreSQL 16 test
database (pgvector 0.8.7 instance), not typed by hand.

| File | Produced by | What it proves |
| --- | --- | --- |
| `pytest-run.txt` | `python -m pytest -v` | full suite green, `EXIT=0` |
| `alembic-upgrade.txt` | `python -m alembic upgrade head` on a brand-new empty database | migrations apply cleanly, `EXIT=0` |
| `ac1-search.txt` | `python -m docs.checks.run_evidence` | initials / full pinyin / alias each find the tag; contains dict + path |
| `ac2-order.txt` | same | q=国际 returns exact -> prefix -> contains; two identical calls give identical order |
| `ac3-rename.txt` | same | after rename, new initials `gjhz` hit, old initials `gjjl` miss; zero empty pinyin rows |

`run_evidence.py` builds an isolated schema, seeds fictional data, prints
results and drops the schema. Re-run with:

```
export DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<db>
python -m docs.checks.run_evidence
```