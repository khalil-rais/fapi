"""Gateway-Bezug für Alarme und eindeutiger Index für offene Alarme.

Revision ID: 0003_alert_deduplication
Revises: 0002_telemetry_hypertable
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_alert_deduplication"
down_revision: str | None = "0002_telemetry_hypertable"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("alerts", sa.Column("gateway_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        op.f("fk_alerts_gateway_id_gateways"),
        "alerts",
        "gateways",
        ["gateway_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "uq_alerts_open",
        "alerts",
        ["heating_system_id", "rule_code", "gateway_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'resolved'"),
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    op.drop_index("uq_alerts_open", table_name="alerts")
    op.drop_constraint(op.f("fk_alerts_gateway_id_gateways"), "alerts", type_="foreignkey")
    op.drop_column("alerts", "gateway_id")
