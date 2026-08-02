"""add_monitor_targets

Revision ID: 20260802_0002
Revises: 20260729_0001
Create Date: 2026-08-02 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260802_0002"
down_revision: Union[str, None] = "20260729_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建巡检目标表，并给诊断任务增加巡检来源。"""
    op.create_table(
        "monitor_targets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("target_url", sa.String(length=2048), nullable=False),
        sa.Column("docker_service", sa.String(length=255), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("last_checked_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_diagnosis_task_id", sa.Integer(), nullable=True),
        sa.Column("last_status", sa.String(length=50), nullable=False),
        sa.Column("failure_count", sa.Integer(), nullable=False),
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
    op.create_index(op.f("ix_monitor_targets_id"), "monitor_targets", ["id"])
    op.create_index(op.f("ix_monitor_targets_name"), "monitor_targets", ["name"])
    op.create_index(
        op.f("ix_monitor_targets_target_url"),
        "monitor_targets",
        ["target_url"],
    )
    op.create_index(
        op.f("ix_monitor_targets_docker_service"),
        "monitor_targets",
        ["docker_service"],
    )
    op.create_index(
        op.f("ix_monitor_targets_enabled"),
        "monitor_targets",
        ["enabled"],
    )
    op.create_index(
        op.f("ix_monitor_targets_last_checked_at"),
        "monitor_targets",
        ["last_checked_at"],
    )
    op.create_index(
        op.f("ix_monitor_targets_last_diagnosis_task_id"),
        "monitor_targets",
        ["last_diagnosis_task_id"],
    )
    op.create_index(
        op.f("ix_monitor_targets_last_status"),
        "monitor_targets",
        ["last_status"],
    )
    op.add_column(
        "diagnosis_tasks",
        sa.Column("monitor_target_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_diagnosis_tasks_monitor_target_id"),
        "diagnosis_tasks",
        ["monitor_target_id"],
    )


def downgrade() -> None:
    """回滚巡检目标表和诊断任务巡检来源字段。"""
    op.drop_index(op.f("ix_diagnosis_tasks_monitor_target_id"), "diagnosis_tasks")
    op.drop_column("diagnosis_tasks", "monitor_target_id")
    op.drop_index(op.f("ix_monitor_targets_last_status"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_last_diagnosis_task_id"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_last_checked_at"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_enabled"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_docker_service"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_target_url"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_name"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_id"), "monitor_targets")
    op.drop_table("monitor_targets")
