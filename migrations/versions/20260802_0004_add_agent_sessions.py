"""add_agent_sessions

Revision ID: 20260802_0004
Revises: 20260802_0003
Create Date: 2026-08-02 16:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260802_0004"
down_revision: Union[str, None] = "20260802_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="collecting",
            nullable=False,
        ),
        sa.Column("intent", sa.String(length=80), nullable=True),
        sa.Column("target_url", sa.String(length=2048), nullable=True),
        sa.Column("docker_service", sa.String(length=255), nullable=True),
        sa.Column("last_diagnosis_task_id", sa.Integer(), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=True),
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
    op.create_index(op.f("ix_agent_sessions_id"), "agent_sessions", ["id"])
    op.create_index(op.f("ix_agent_sessions_title"), "agent_sessions", ["title"])
    op.create_index(op.f("ix_agent_sessions_status"), "agent_sessions", ["status"])
    op.create_index(op.f("ix_agent_sessions_intent"), "agent_sessions", ["intent"])
    op.create_index(
        op.f("ix_agent_sessions_target_url"),
        "agent_sessions",
        ["target_url"],
    )
    op.create_index(
        op.f("ix_agent_sessions_docker_service"),
        "agent_sessions",
        ["docker_service"],
    )
    op.create_index(
        op.f("ix_agent_sessions_last_diagnosis_task_id"),
        "agent_sessions",
        ["last_diagnosis_task_id"],
    )

    op.create_table(
        "agent_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "message_metadata",
            sa.JSON(),
            server_default=sa.text("'{}'::json"),
            nullable=False,
        ),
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
    op.create_index(op.f("ix_agent_messages_id"), "agent_messages", ["id"])
    op.create_index(
        op.f("ix_agent_messages_session_id"),
        "agent_messages",
        ["session_id"],
    )
    op.create_index(op.f("ix_agent_messages_role"), "agent_messages", ["role"])

    op.add_column(
        "diagnosis_tasks",
        sa.Column("agent_session_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_diagnosis_tasks_agent_session_id"),
        "diagnosis_tasks",
        ["agent_session_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_diagnosis_tasks_agent_session_id"), "diagnosis_tasks")
    op.drop_column("diagnosis_tasks", "agent_session_id")

    op.drop_index(op.f("ix_agent_messages_role"), "agent_messages")
    op.drop_index(op.f("ix_agent_messages_session_id"), "agent_messages")
    op.drop_index(op.f("ix_agent_messages_id"), "agent_messages")
    op.drop_table("agent_messages")

    op.drop_index(op.f("ix_agent_sessions_last_diagnosis_task_id"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_docker_service"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_target_url"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_intent"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_status"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_title"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_id"), "agent_sessions")
    op.drop_table("agent_sessions")
