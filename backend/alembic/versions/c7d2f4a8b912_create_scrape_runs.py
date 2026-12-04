"""create_scrape_runs

Revision ID: c7d2f4a8b912
Revises: a3b9e7c1d508
Create Date: 2026-12-04 18:00:00.000000

Creates the ``scrape_runs`` audit table to persist live portal scrape run history
(including dry runs and failed runs) for UI visibility and API cooldown enforcement.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c7d2f4a8b912"
down_revision: Union[str, None] = "a3b9e7c1d508"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "scrape_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=False),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("category_urls_json", sa.Text(), nullable=False),
        sa.Column("dry_run", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("urls_requested", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "urls_blocked_by_robots", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("urls_failed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("rows_fetched", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("rows_kept", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "rows_skipped_irrelevant", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("rows_staged", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("skipped_duplicates", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("errors_json", sa.Text(), nullable=True),
        sa.Column(
            "trigger", sa.String(length=16), server_default=sa.text("'cli'"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scrape_runs_started_at", "scrape_runs", ["started_at"], unique=False)
    op.create_index("ix_scrape_runs_trigger", "scrape_runs", ["trigger"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_scrape_runs_trigger", table_name="scrape_runs")
    op.drop_index("ix_scrape_runs_started_at", table_name="scrape_runs")
    op.drop_table("scrape_runs")
