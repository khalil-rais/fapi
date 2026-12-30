"""Telemetrie-Hypertable in TimescaleDB inkl. Zeitreihen-Index.

Revision ID: 0002_telemetry_hypertable
Revises: 0001_initial_schema
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_telemetry_hypertable"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "telemetry",
        sa.Column("heating_system_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gateway_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("flow_temp_c", sa.Float(), nullable=False),
        sa.Column("return_temp_c", sa.Float(), nullable=False),
        sa.Column("outdoor_temp_c", sa.Float(), nullable=False),
        sa.Column("pressure_bar", sa.Float(), nullable=False),
        sa.Column("energy_kwh", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["gateway_id"],
            ["gateways.id"],
            name=op.f("fk_telemetry_gateway_id_gateways"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["heating_system_id"],
            ["heating_systems.id"],
            name=op.f("fk_telemetry_heating_system_id_heating_systems"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("heating_system_id", "timestamp", name=op.f("pk_telemetry")),
    )
    op.create_index(
        "ix_telemetry_heating_system_id_timestamp_desc",
        "telemetry",
        ["heating_system_id", sa.text("timestamp DESC")],
    )
    op.execute("SELECT create_hypertable('telemetry', 'timestamp', if_not_exists => TRUE)")


def downgrade() -> None:
    op.drop_index("ix_telemetry_heating_system_id_timestamp_desc", table_name="telemetry")
    op.drop_table("telemetry")
