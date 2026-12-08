"""add_guideline_values_unique_constraint

Revision ID: f0a5c7d1e245
Revises: e9f4b6c0d134
Create Date: 2026-12-08 15:30:00.000000

Adds a unique constraint on ``(locality_id, street_name, land_type, as_of_date)``
to ``guideline_values`` so repeated CSV imports cannot create duplicate street rows.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f0a5c7d1e245"
down_revision: Union[str, None] = "e9f4b6c0d134"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CONSTRAINT_NAME = "uq_guideline_values_loc_street_lt_date"


def upgrade() -> None:
    with op.batch_alter_table("guideline_values") as batch_op:
        batch_op.create_unique_constraint(
            CONSTRAINT_NAME,
            ["locality_id", "street_name", "land_type", "as_of_date"],
        )


def downgrade() -> None:
    with op.batch_alter_table("guideline_values") as batch_op:
        batch_op.drop_constraint(CONSTRAINT_NAME, type_="unique")
