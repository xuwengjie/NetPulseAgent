"""add_diagnosis_tasks

Revision ID: 20260729_0001
Revises: e69999560f4f
Create Date: 2026-07-29 16:55:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260729_0001"
down_revision: Union[str, None] = "e69999560f4f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建诊断任务表。"""
    op.create_table(
        "diagnosis_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("target_url", sa.String(length=2048), nullable=False),
        sa.Column("host", sa.String(length=255), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("docker_service", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("overall_status", sa.String(length=50), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=True),
        sa.Column("agent_report", sa.Text(), nullable=True),
        sa.Column("raw_results", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_diagnosis_tasks_id"), "diagnosis_tasks", ["id"])
    op.create_index(
        op.f("ix_diagnosis_tasks_target_url"),
        "diagnosis_tasks",
        ["target_url"],
    )
    op.create_index(op.f("ix_diagnosis_tasks_host"), "diagnosis_tasks", ["host"])
    op.create_index(
        op.f("ix_diagnosis_tasks_docker_service"),
        "diagnosis_tasks",
        ["docker_service"],
    )
    op.create_index(
        op.f("ix_diagnosis_tasks_status"),
        "diagnosis_tasks",
        ["status"],
    )
    op.create_index(
        op.f("ix_diagnosis_tasks_overall_status"),
        "diagnosis_tasks",
        ["overall_status"],
    )


def downgrade() -> None:
    """删除诊断任务表。"""
    op.drop_index(op.f("ix_diagnosis_tasks_overall_status"), "diagnosis_tasks")
    op.drop_index(op.f("ix_diagnosis_tasks_status"), "diagnosis_tasks")
    op.drop_index(op.f("ix_diagnosis_tasks_docker_service"), "diagnosis_tasks")
    op.drop_index(op.f("ix_diagnosis_tasks_host"), "diagnosis_tasks")
    op.drop_index(op.f("ix_diagnosis_tasks_target_url"), "diagnosis_tasks")
    op.drop_index(op.f("ix_diagnosis_tasks_id"), "diagnosis_tasks")
    op.drop_table("diagnosis_tasks")
