import pytest

import app.models  # noqa: F401
from app.db.base import Base


@pytest.mark.test_id("TC-011")
def test_all_expected_tables_are_registered() -> None:
    expected = {"buildings", "heating_systems", "gateways", "alerts", "commands", "telemetry"}
    assert expected == set(Base.metadata.tables.keys())


@pytest.mark.test_id("TC-012")
def test_expected_relational_indexes_exist() -> None:
    indexes = {index.name for table in Base.metadata.tables.values() for index in table.indexes}
    expected_indexes = {
        "ix_buildings_is_archived",
        "ix_heating_systems_building_id",
        "ix_heating_systems_system_type",
        "ix_heating_systems_is_archived",
        "ix_gateways_heating_system_id",
        "ix_gateways_status",
        "ix_alerts_heating_system_id_status",
        "ix_alerts_heating_system_id_rule_code_status",
        "uq_alerts_open",
        "ix_commands_heating_system_id_created_at",
        "ix_commands_gateway_id_status",
        "ix_telemetry_heating_system_id_timestamp_desc",
    }
    assert expected_indexes.issubset(indexes)
