"""Add nullable published_date column to infrastructure_notices.

Revision ID: a7c9e2b4d108
Revises: f0a5c7d1e245
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "a7c9e2b4d108"
down_revision = "f0a5c7d1e245"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "infrastructure_notices" not in inspector.get_table_names():
        return
    existing_cols = {c["name"] for c in inspector.get_columns("infrastructure_notices")}
    if "published_date" not in existing_cols:
        with op.batch_alter_table("infrastructure_notices") as batch_op:
            batch_op.add_column(sa.Column("published_date", sa.Date(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "infrastructure_notices" not in inspector.get_table_names():
        return
    existing_cols = {c["name"] for c in inspector.get_columns("infrastructure_notices")}
    if "published_date" in existing_cols:
        with op.batch_alter_table("infrastructure_notices") as batch_op:
            batch_op.drop_column("published_date")
