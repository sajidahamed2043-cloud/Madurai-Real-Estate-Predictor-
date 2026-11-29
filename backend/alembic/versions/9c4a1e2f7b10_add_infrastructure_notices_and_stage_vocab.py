"""add_infrastructure_notices_and_stage_vocab

Revision ID: 9c4a1e2f7b10
Revises: eb8cf53087b5
Create Date: 2026-11-29 16:45:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c4a1e2f7b10"
down_revision: Union[str, None] = "eb8cf53087b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STAGE_REMAP: dict[str, str] = {
    "proposed": "announced",
    "approved": "announced",
    "tender_floated": "tendered",
    "delayed": "on_hold",
}


def remap_stage_values(connection: sa.Connection) -> None:
    """Remap legacy stage values in infrastructure_projects and project_stage_histories.

    Raises RuntimeError before making changes if any project has two stage_history rows
    sharing the same effective_from date.
    """
    conflicts = connection.execute(
        sa.text(
            "SELECT project_id, effective_from, COUNT(*) AS cnt "
            "FROM project_stage_histories "
            "GROUP BY project_id, effective_from "
            "HAVING COUNT(*) > 1"
        )
    ).fetchall()
    if conflicts:
        raise RuntimeError(
            "Cannot remap stage values: project_stage_histories contains duplicate "
            f"(project_id, effective_from) rows: {conflicts}"
        )

    for old_stage, new_stage in STAGE_REMAP.items():
        connection.execute(
            sa.text(
                "UPDATE infrastructure_projects SET status = :new_stage WHERE status = :old_stage"
            ),
            {"old_stage": old_stage, "new_stage": new_stage},
        )
        connection.execute(
            sa.text(
                "UPDATE project_stage_histories SET stage = :new_stage WHERE stage = :old_stage"
            ),
            {"old_stage": old_stage, "new_stage": new_stage},
        )


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Add nullable intelligence columns to canonical infrastructure_projects table.
    with op.batch_alter_table("infrastructure_projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("locality_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("confidence", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("raw_text", sa.Text(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_infrastructure_projects_locality_id"),
            ["locality_id"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_infrastructure_projects_locality_id_localities",
            "localities",
            ["locality_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # 2. Remap legacy stage vocabulary after checking for effective_from conflicts.
    remap_stage_values(bind)

    # 3. Create staging review-queue table: infrastructure_notices.
    op.create_table(
        "infrastructure_notices",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("project_type", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=True),
        sa.Column("locality_id", sa.Integer(), nullable=True),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("source_url", sa.String(length=255), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "review_status",
            sa.String(length=16),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "extracted_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["locality_id"],
            ["localities.id"],
            name="fk_infrastructure_notices_locality_id_localities",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_url",
            "title",
            name="uq_infrastructure_notices_source_url_title",
        ),
    )
    with op.batch_alter_table("infrastructure_notices", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_infrastructure_notices_title"), ["title"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_infrastructure_notices_project_type"),
            ["project_type"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_infrastructure_notices_status"),
            ["status"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_infrastructure_notices_locality_id"),
            ["locality_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_infrastructure_notices_source_url"),
            ["source_url"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_infrastructure_notices_review_status"),
            ["review_status"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()

    # 1. Drop staging table.
    with op.batch_alter_table("infrastructure_notices", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_infrastructure_notices_review_status"))
        batch_op.drop_index(batch_op.f("ix_infrastructure_notices_source_url"))
        batch_op.drop_index(batch_op.f("ix_infrastructure_notices_locality_id"))
        batch_op.drop_index(batch_op.f("ix_infrastructure_notices_status"))
        batch_op.drop_index(batch_op.f("ix_infrastructure_notices_project_type"))
        batch_op.drop_index(batch_op.f("ix_infrastructure_notices_title"))
    op.drop_table("infrastructure_notices")

    # 2. Best-effort reverse stage remap so legacy validators remain satisfied.
    for new_stage, old_stage in (("announced", "proposed"), ("tendered", "approved")):
        bind.execute(
            sa.text(
                "UPDATE infrastructure_projects SET status = :old_stage WHERE status = :new_stage"
            ),
            {"old_stage": old_stage, "new_stage": new_stage},
        )
        bind.execute(
            sa.text(
                "UPDATE project_stage_histories SET stage = :old_stage WHERE stage = :new_stage"
            ),
            {"old_stage": old_stage, "new_stage": new_stage},
        )

    # 3. Remove added columns from infrastructure_projects.
    with op.batch_alter_table("infrastructure_projects", schema=None) as batch_op:
        batch_op.drop_constraint(
            "fk_infrastructure_projects_locality_id_localities",
            type_="foreignkey",
        )
        batch_op.drop_index(batch_op.f("ix_infrastructure_projects_locality_id"))
        batch_op.drop_column("raw_text")
        batch_op.drop_column("confidence")
        batch_op.drop_column("locality_id")
