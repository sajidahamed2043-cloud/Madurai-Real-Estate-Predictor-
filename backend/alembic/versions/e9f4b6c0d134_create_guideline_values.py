"""create_guideline_values

Revision ID: e9f4b6c0d134
Revises: d8e3a5b9c023
Create Date: 2026-12-07 19:50:00.000000

Creates the ``guideline_values`` table for official/manual street-level guideline rates
normalised to INR per sq ft. Stores no owner names or personal data.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e9f4b6c0d134"
down_revision: Union[str, None] = "d8e3a5b9c023"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "guideline_values",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("locality_id", sa.Integer(), nullable=False),
        sa.Column("street_name", sa.String(length=255), nullable=False),
        sa.Column("land_type", sa.String(length=32), nullable=True),
        sa.Column("rate_value", sa.Float(), nullable=False),
        sa.Column("rate_unit", sa.String(length=16), nullable=False),
        sa.Column("rate_per_sqft", sa.Float(), nullable=False),
        sa.Column("source_url", sa.String(length=512), nullable=True),
        sa.Column("source_note", sa.Text(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("is_sample", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["locality_id"],
            ["localities.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_guideline_values_locality_id", "guideline_values", ["locality_id"], unique=False
    )
    op.create_index(
        "ix_guideline_values_land_type", "guideline_values", ["land_type"], unique=False
    )
    op.create_index(
        "ix_guideline_values_is_sample", "guideline_values", ["is_sample"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_guideline_values_is_sample", table_name="guideline_values")
    op.drop_index("ix_guideline_values_land_type", table_name="guideline_values")
    op.drop_index("ix_guideline_values_locality_id", table_name="guideline_values")
    op.drop_table("guideline_values")
