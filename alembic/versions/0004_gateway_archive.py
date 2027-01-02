"""Archivierung von Gateways; die Seriennummer ist nur unter aktiven Gateways eindeutig.

Revision ID: 0004_gateway_archive
Revises: 0003_alert_deduplication
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_gateway_archive"
down_revision: str | None = "0003_alert_deduplication"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "gateways",
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Der Standardwert gilt nur für vorhandene Zeilen, neue Werte setzt SQLAlchemy.
    op.alter_column("gateways", "is_archived", server_default=None)
    op.drop_constraint(op.f("uq_gateways_serial_number"), "gateways", type_="unique")
    op.create_index(
        "uq_gateways_serial_number_active",
        "gateways",
        ["serial_number"],
        unique=True,
        postgresql_where=sa.text("NOT is_archived"),
    )


def downgrade() -> None:
    # Schlägt fehl, wenn eine Seriennummer nach einer Archivierung erneut vergeben wurde.
    op.drop_index("uq_gateways_serial_number_active", table_name="gateways")
    op.create_unique_constraint(op.f("uq_gateways_serial_number"), "gateways", ["serial_number"])
    op.drop_column("gateways", "is_archived")
