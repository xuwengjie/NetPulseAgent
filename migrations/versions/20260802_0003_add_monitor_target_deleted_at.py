"""add_monitor_target_deleted_at

Revision ID: 20260802_0003
Revises: 20260802_0002
Create Date: 2026-08-02 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260802_0003"
down_revision: Union[str, None] = "20260802_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add soft-delete timestamp to monitor targets."""
    op.add_column(
        "monitor_targets",
        sa.Column("deleted_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_monitor_targets_deleted_at"),
        "monitor_targets",
        ["deleted_at"],
    )


def downgrade() -> None:
    """Remove soft-delete timestamp from monitor targets."""
    op.drop_index(op.f("ix_monitor_targets_deleted_at"), "monitor_targets")
    op.drop_column("monitor_targets", "deleted_at")
