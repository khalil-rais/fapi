"""Initiales Datenbankschema für Gebäude, Heizungsanlagen, Gateways, Alarme und Befehle.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    system_type = postgresql.ENUM(
        "gas", "heat_pump", "district_heating", "hybrid", name="system_type"
    )
    gateway_status = postgresql.ENUM("online", "offline", name="gateway_status")
    alert_severity = postgresql.ENUM("warning", "critical", name="alert_severity")
    alert_status = postgresql.ENUM("active", "acknowledged", "resolved", name="alert_status")
    command_status = postgresql.ENUM(
        "pending", "sent", "acknowledged", "failed", name="command_status"
    )

    op.create_table(
        "buildings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=False),
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_buildings")),
    )
    op.create_index("ix_buildings_is_archived", "buildings", ["is_archived"])

    op.create_table(
        "heating_systems",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("building_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("system_type", system_type, nullable=False),
        sa.Column("nominal_power_kw", sa.Float(), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("target_flow_temp_c", sa.Float(), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["building_id"],
            ["buildings.id"],
            name=op.f("fk_heating_systems_building_id_buildings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_heating_systems")),
    )
    op.create_index("ix_heating_systems_building_id", "heating_systems", ["building_id"])
    op.create_index("ix_heating_systems_system_type", "heating_systems", ["system_type"])
    op.create_index("ix_heating_systems_is_archived", "heating_systems", ["is_archived"])

    op.create_table(
        "gateways",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("heating_system_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("serial_number", sa.String(length=100), nullable=False),
        sa.Column("status", gateway_status, nullable=False),
        sa.Column("firmware_version", sa.String(length=50), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["heating_system_id"],
            ["heating_systems.id"],
            name=op.f("fk_gateways_heating_system_id_heating_systems"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gateways")),
        sa.UniqueConstraint("serial_number", name=op.f("uq_gateways_serial_number")),
    )
    op.create_index("ix_gateways_heating_system_id", "gateways", ["heating_system_id"])
    op.create_index("ix_gateways_status", "gateways", ["status"])

    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("heating_system_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_code", sa.String(length=80), nullable=False),
        sa.Column("severity", alert_severity, nullable=False),
        sa.Column("status", alert_status, nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["heating_system_id"],
            ["heating_systems.id"],
            name=op.f("fk_alerts_heating_system_id_heating_systems"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alerts")),
    )
    op.create_index("ix_alerts_heating_system_id_status", "alerts", ["heating_system_id", "status"])
    op.create_index(
        "ix_alerts_heating_system_id_rule_code_status",
        "alerts",
        ["heating_system_id", "rule_code", "status"],
    )

    op.create_table(
        "commands",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("heating_system_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("gateway_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("command_type", sa.String(length=80), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", command_status, nullable=False),
        sa.Column("issued_by", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["gateway_id"],
            ["gateways.id"],
            name=op.f("fk_commands_gateway_id_gateways"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["heating_system_id"],
            ["heating_systems.id"],
            name=op.f("fk_commands_heating_system_id_heating_systems"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_commands")),
    )
    op.create_index(
        "ix_commands_heating_system_id_created_at",
        "commands",
        ["heating_system_id", "created_at"],
    )
    op.create_index("ix_commands_gateway_id_status", "commands", ["gateway_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_commands_gateway_id_status", table_name="commands")
    op.drop_index("ix_commands_heating_system_id_created_at", table_name="commands")
    op.drop_table("commands")

    op.drop_index("ix_alerts_heating_system_id_rule_code_status", table_name="alerts")
    op.drop_index("ix_alerts_heating_system_id_status", table_name="alerts")
    op.drop_table("alerts")

    op.drop_index("ix_gateways_status", table_name="gateways")
    op.drop_index("ix_gateways_heating_system_id", table_name="gateways")
    op.drop_table("gateways")

    op.drop_index("ix_heating_systems_is_archived", table_name="heating_systems")
    op.drop_index("ix_heating_systems_system_type", table_name="heating_systems")
    op.drop_index("ix_heating_systems_building_id", table_name="heating_systems")
    op.drop_table("heating_systems")

    op.drop_index("ix_buildings_is_archived", table_name="buildings")
    op.drop_table("buildings")

    for enum_name in (
        "command_status",
        "alert_status",
        "alert_severity",
        "gateway_status",
        "system_type",
    ):
        postgresql.ENUM(name=enum_name).drop(op.get_bind(), checkfirst=True)
