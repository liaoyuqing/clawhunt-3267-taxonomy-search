"""add persisted pinyin columns, indexes and backfill

Revision ID: 0002_tag_pinyin
Revises: 0001_initial
Create Date: 2026-12-04

The backfill imports app.domain.pinyin.compute / alias_pinyin so the stored
format is byte-for-byte identical to what the runtime write path produces.
There is exactly one pinyin implementation in the project; this migration must
never re-implement it (a divergent backfill once produced space-containing
strings that the runtime compute() would never emit).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_tag_pinyin"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

BATCH = 500


def upgrade() -> None:
    op.add_column("tag", sa.Column("pinyin_full", sa.String(256), server_default="", nullable=False))
    op.add_column("tag", sa.Column("pinyin_initials", sa.String(128), server_default="", nullable=False))
    op.add_column("tag", sa.Column("aliases_pinyin", sa.Text(), server_default="", nullable=False))
    op.create_index("ix_tag_pinyin_full", "tag", ["pinyin_full"])
    op.create_index("ix_tag_pinyin_initials", "tag", ["pinyin_initials"])
    _backfill()


def _backfill() -> None:
    _backfill_with(op.get_bind())


def _backfill_with(conn) -> None:
    """Backfill every tag row from the single runtime implementation.

    Exposed (module-level, connection-accepting) so tests can drive the exact
    same code path against a scratch schema and prove the stored format equals
    compute() output character for character.
    """
    # Delayed import: a plain `alembic upgrade` on a DB with no tags must not
    # require pypinyin to be installed. Importing here keeps the dependency
    # optional while still guaranteeing a single implementation.
    from app.domain.pinyin import alias_pinyin, compute

    offset = 0
    while True:
        rows = conn.execute(
            sa.text("SELECT id, name, aliases FROM tag ORDER BY id LIMIT :lim OFFSET :off"),
            {"lim": BATCH, "off": offset},
        ).fetchall()
        if not rows:
            break
        for row in rows:
            full, initials = compute(row.name or "")
            conn.execute(
                sa.text(
                    "UPDATE tag SET pinyin_full = :pf, pinyin_initials = :pi, aliases_pinyin = :ap WHERE id = :id"
                ),
                {"pf": full, "pi": initials, "ap": alias_pinyin(row.aliases), "id": row.id},
            )
        offset += BATCH


def downgrade() -> None:
    op.drop_index("ix_tag_pinyin_initials", table_name="tag")
    op.drop_index("ix_tag_pinyin_full", table_name="tag")
    op.drop_column("tag", "aliases_pinyin")
    op.drop_column("tag", "pinyin_initials")
    op.drop_column("tag", "pinyin_full")