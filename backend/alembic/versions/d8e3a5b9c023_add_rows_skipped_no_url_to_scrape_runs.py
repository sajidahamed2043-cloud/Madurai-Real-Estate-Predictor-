"""add_rows_skipped_no_url_to_scrape_runs

Revision ID: d8e3a5b9c023
Revises: c7d2f4a8b912
Create Date: 2026-12-04 18:36:00.000000

Adds ``rows_skipped_no_url`` to ``scrape_runs`` so that
``rows_fetched == rows_kept + rows_skipped_irrelevant + rows_skipped_no_url``.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8e3a5b9c023"
down_revision: Union[str, None] = "c7d2f4a8b912"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "scrape_runs",
        sa.Column(
            "rows_skipped_no_url",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("scrape_runs", "rows_skipped_no_url")
