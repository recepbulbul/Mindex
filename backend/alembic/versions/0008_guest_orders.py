"""Orders of MCP guests in recorded experiments: `guest_orders` (F9, #15).

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "guest_orders",
        sa.Column("experiment_agent_id", sa.UUID(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("decision", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["experiment_agent_id"],
            ["experiment_agents.id"],
            name=op.f("fk_guest_orders_experiment_agent_id_experiment_agents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("experiment_agent_id", "day", name=op.f("pk_guest_orders")),
    )


def downgrade() -> None:
    op.drop_table("guest_orders")
