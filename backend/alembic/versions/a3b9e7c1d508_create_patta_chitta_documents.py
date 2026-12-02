"""create_patta_chitta_documents

Revision ID: a3b9e7c1d508
Revises: f1a7c3e9d204
Create Date: 2026-12-02 19:40:00.000000

Creates the typed ``patta_chitta_documents`` table for HTTP-uploaded patta/chitta
OCR extractions with review queue status and redacted OCR text storage.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a3b9e7c1d508"
down_revision: Union[str, None] = "f1a7c3e9d204"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "patta_chitta_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("locality_id", sa.Integer(), nullable=True),
        sa.Column("survey_number", sa.String(length=64), nullable=True),
        sa.Column("extracted_area_value", sa.Float(), nullable=True),
        sa.Column("extracted_area_unit", sa.String(length=32), nullable=True),
        sa.Column("land_classification", sa.String(length=64), nullable=True),
        sa.Column(
            "upload_timestamp",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("redacted_ocr_text", sa.Text(), nullable=False),
        sa.Column(
            "extraction_confidence",
            sa.Float(),
            server_default=sa.text("0.0"),
            nullable=False,
        ),
        sa.Column(
            "review_status",
            sa.String(length=32),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["locality_id"],
            ["localities.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_patta_chitta_documents_locality_id",
        "patta_chitta_documents",
        ["locality_id"],
        unique=False,
    )
    op.create_index(
        "ix_patta_chitta_documents_review_status",
        "patta_chitta_documents",
        ["review_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_patta_chitta_documents_review_status", table_name="patta_chitta_documents")
    op.drop_index("ix_patta_chitta_documents_locality_id", table_name="patta_chitta_documents")
    op.drop_table("patta_chitta_documents")
