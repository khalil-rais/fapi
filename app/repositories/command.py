import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.command import Command
from app.models.enums import CommandStatus, CommandType
from app.models.heating_system import HeatingSystem


class CommandRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, command: Command) -> None:
        self._session.add(command)
        await self._session.commit()

    async def get(self, command_id: uuid.UUID) -> Command | None:
        return await self._session.get(Command, command_id, populate_existing=True)

    async def mark_sent(self, command_id: uuid.UUID, at: datetime) -> None:
        await self._session.execute(
            update(Command).where(Command.id == command_id).values(sent_at=at)
        )
        # Die Antwort des Gateways kann schneller sein als diese Aktualisierung.
        await self._session.execute(
            update(Command)
            .where(Command.id == command_id, Command.status == CommandStatus.PENDING)
            .values(status=CommandStatus.SENT)
        )
        await self._session.commit()

    async def mark_unsent(self, command_id: uuid.UUID, error: str) -> None:
        await self._session.execute(
            update(Command)
            .where(Command.id == command_id, Command.status == CommandStatus.PENDING)
            .values(status=CommandStatus.FAILED, error_message=error)
        )
        await self._session.commit()

    async def record_ack(
        self,
        *,
        gateway_id: uuid.UUID,
        command_id: uuid.UUID,
        status: CommandStatus,
        error: str | None,
        at: datetime,
    ) -> bool:
        """Speichert die erste Antwort und übernimmt einen bestätigten Vorlauf-Sollwert."""
        stmt = (
            update(Command)
            .where(
                Command.id == command_id,
                Command.gateway_id == gateway_id,
                Command.status.in_([CommandStatus.PENDING, CommandStatus.SENT]),
            )
            .values(status=status, error_message=error, acknowledged_at=at)
            .returning(Command)
            .execution_options(populate_existing=True)
        )
        command = await self._session.scalar(stmt)
        if (
            command is not None
            and status == CommandStatus.ACKNOWLEDGED
            and command.command_type == CommandType.SET_FLOW_TEMPERATURE
        ):
            await self._apply_target_flow_temp(command)
        await self._session.commit()
        return command is not None

    async def _apply_target_flow_temp(self, command: Command) -> None:
        # Die Sperre kommt vor der Prüfung, damit parallele Bestätigungen einander sehen.
        system = await self._session.scalar(
            select(HeatingSystem)
            .where(HeatingSystem.id == command.heating_system_id)
            .with_for_update(key_share=True)
        )
        newer = await self._session.scalar(
            select(Command.id)
            .where(
                Command.heating_system_id == command.heating_system_id,
                Command.command_type == CommandType.SET_FLOW_TEMPERATURE,
                Command.status == CommandStatus.ACKNOWLEDGED,
                Command.created_at > command.created_at,
            )
            .limit(1)
        )
        # Eine verspätete Bestätigung darf einen neueren Sollwert nicht überschreiben.
        if system is not None and newer is None:
            system.target_flow_temp_c = command.payload["target_flow_temp_c"]

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        gateway_id: uuid.UUID | None = None,
        status: CommandStatus | None = None,
        command_type: CommandType | None = None,
    ) -> tuple[list[Command], int]:
        stmt = select(Command)
        if heating_system_id is not None:
            stmt = stmt.where(Command.heating_system_id == heating_system_id)
        if gateway_id is not None:
            stmt = stmt.where(Command.gateway_id == gateway_id)
        if status is not None:
            stmt = stmt.where(Command.status == status)
        if command_type is not None:
            stmt = stmt.where(Command.command_type == command_type)

        total = await self._session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = await self._session.scalars(
            stmt.order_by(Command.created_at.desc(), Command.id).limit(limit).offset(offset)
        )
        return [*rows.all()], total or 0
