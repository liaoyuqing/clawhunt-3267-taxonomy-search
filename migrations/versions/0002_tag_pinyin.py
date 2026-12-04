"""add persisted pinyin columns, indexes and backfill

Revision ID: 0002_tag_pinyin
Revises: 0001_initial
Create Date: 2026-12-04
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
    # Import here so a plain `alembic upgrade` does not require pypinyin until
    # the backfill actually runs.
    from pypinyin import Style, lazy_pinyin

    conn = op.get_bind()
    offset = 0
    while True:
        rows = conn.execute(
            sa.text("SELECT id, name, aliases FROM tag ORDER BY id LIMIT :lim OFFSET :off"),
            {"lim": BATCH, "off": offset},
        ).fetchall()
        if not rows:
            break
        for row in rows:
            name = row.name or ""
            full = "".join(lazy_pinyin(name)).lower()
            initials = "".join(lazy_pinyin(name, style=Style.FIRST_LETTER)).lower()
            alias_chunks = []
            for alias in row.aliases or []:
                af = "".join(lazy_pinyin(alias)).lower()
                ai = "".join(lazy_pinyin(alias, style=Style.FIRST_LETTER)).lower()
                alias_chunks.append(af + "|" + ai)
            conn.execute(
                sa.text(
                    "UPDATE tag SET pinyin_full = :pf, pinyin_initials = :pi, aliases_pinyin = :ap WHERE id = :id"
                ),
                {"pf": full, "pi": initials, "ap": "\n".join(alias_chunks), "id": row.id},
            )
        offset += BATCH


def downgrade() -> None:
    op.drop_index("ix_tag_pinyin_initials", table_name="tag")
    op.drop_index("ix_tag_pinyin_full", table_name="tag")
    op.drop_column("tag", "aliases_pinyin")
    op.drop_column("tag", "pinyin_initials")
    op.drop_column("tag", "pinyin_full")