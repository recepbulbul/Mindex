"""Closed daily bars of live mode: `prices` (F4, #10).

Revision ID: 0007
Revises: 0005
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "prices",
        sa.Column("asset", sa.Text(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("open", sa.Numeric(20, 8), nullable=False),
        sa.Column("high", sa.Numeric(20, 8), nullable=False),
        sa.Column("low", sa.Numeric(20, 8), nullable=False),
        sa.Column("close", sa.Numeric(20, 8), nullable=False),
        sa.Column("volume", sa.Numeric(28, 8), nullable=False),
        sa.Column("fear_greed", sa.SmallInteger(), nullable=True),
        sa.Column("funding_rate", sa.Numeric(12, 8), nullable=True),
        sa.ForeignKeyConstraint(["asset"], ["assets.symbol"], name=op.f("fk_prices_asset_assets")),
        sa.PrimaryKeyConstraint("asset", "day", name=op.f("pk_prices")),
        sa.CheckConstraint(
            "open > 0 AND high > 0 AND low > 0 AND close > 0", name=op.f("ck_prices_positive")
        ),
        sa.CheckConstraint("volume >= 0", name=op.f("ck_prices_volume_nonnegative")),
        sa.CheckConstraint(
            "low <= LEAST(open, close) AND high >= GREATEST(open, close)",
            name=op.f("ck_prices_ohlc_order"),
        ),
        sa.CheckConstraint("fear_greed BETWEEN 0 AND 100", name=op.f("ck_prices_fear_greed_range")),
    )


def downgrade() -> None:
    op.drop_table("prices")
