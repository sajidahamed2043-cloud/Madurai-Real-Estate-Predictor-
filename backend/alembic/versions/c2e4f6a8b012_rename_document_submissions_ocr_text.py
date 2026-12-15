"""Rename document_submissions.ocr_text to redacted_ocr_text.

Revision ID: c2e4f6a8b012
Revises: a7c9e2b4d108
Create Date: 2026-12-15
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "c2e4f6a8b012"
down_revision = "a7c9e2b4d108"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "document_submissions" not in inspector.get_table_names():
        return
    existing_cols = {c["name"] for c in inspector.get_columns("document_submissions")}
    if "ocr_text" in existing_cols and "redacted_ocr_text" not in existing_cols:
        with op.batch_alter_table("document_submissions", schema=None) as batch_op:
            batch_op.alter_column(
                "ocr_text",
                new_column_name="redacted_ocr_text",
                existing_type=sa.Text(),
                existing_nullable=False,
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "document_submissions" not in inspector.get_table_names():
        return
    existing_cols = {c["name"] for c in inspector.get_columns("document_submissions")}
    if "redacted_ocr_text" in existing_cols and "ocr_text" not in existing_cols:
        with op.batch_alter_table("document_submissions", schema=None) as batch_op:
            batch_op.alter_column(
                "redacted_ocr_text",
                new_column_name="ocr_text",
                existing_type=sa.Text(),
                existing_nullable=False,
            )
