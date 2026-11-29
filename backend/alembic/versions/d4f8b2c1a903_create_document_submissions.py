"""create_document_submissions

Revision ID: d4f8b2c1a903
Revises: 9c4a1e2f7b10
Create Date: 2026-11-29 17:25:00.000000

Creates ONLY the ``document_submissions`` table. Does NOT alter any existing table.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d4f8b2c1a903"
down_revision: Union[str, None] = "9c4a1e2f7b10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_submissions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_filename", sa.String(length=255), nullable=False),
        sa.Column("ocr_text", sa.Text(), nullable=False),
        sa.Column("extracted_json", sa.Text(), nullable=False),
        sa.Column("user_entries_json", sa.Text(), nullable=False),
        sa.Column("final_fields_json", sa.Text(), nullable=False),
        sa.Column("checks_json", sa.Text(), nullable=False),
        sa.Column(
            "document_verified",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("document_submissions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_document_submissions_document_verified"),
            ["document_verified"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("document_submissions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_document_submissions_document_verified"))
    op.drop_table("document_submissions")
