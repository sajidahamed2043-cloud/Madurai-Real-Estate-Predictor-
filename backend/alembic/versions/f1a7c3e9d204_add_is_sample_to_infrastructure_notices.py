"""add_is_sample_to_infrastructure_notices

Revision ID: f1a7c3e9d204
Revises: d4f8b2c1a903
Create Date: 2026-12-02 10:48:00.000000

Adds ``is_sample`` boolean column to ``infrastructure_notices`` and backfills
``is_sample = 1`` for rows whose ``source_url`` host is ``example.madurai.gov.in``
or ``example.invalid`` (exact host or subdomain).
"""

from __future__ import annotations

from typing import Sequence, Union
from urllib.parse import urlparse

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f1a7c3e9d204"
down_revision: Union[str, None] = "d4f8b2c1a903"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SAMPLE_HOSTS: tuple[str, ...] = ("example.madurai.gov.in", "example.invalid")


def _is_sample_host(source_url: str | None) -> bool:
    if not source_url:
        return False
    host = (urlparse(source_url.strip()).hostname or "").lower().rstrip(".")
    if not host:
        return False
    return any(host == blocked or host.endswith(f".{blocked}") for blocked in SAMPLE_HOSTS)


def upgrade() -> None:
    with op.batch_alter_table("infrastructure_notices", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_sample",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, source_url FROM infrastructure_notices")
    ).fetchall()
    sample_ids = [row[0] for row in rows if _is_sample_host(row[1])]
    for notice_id in sample_ids:
        bind.execute(
            sa.text("UPDATE infrastructure_notices SET is_sample = 1 WHERE id = :nid"),
            {"nid": notice_id},
        )
    print(f"Backfilled is_sample=1 for {len(sample_ids)} infrastructure_notices row(s).")


def downgrade() -> None:
    with op.batch_alter_table("infrastructure_notices", schema=None) as batch_op:
        batch_op.drop_column("is_sample")
