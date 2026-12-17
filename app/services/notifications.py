"""Уведомления: паттерн Strategy (каналы доставки) + диспетчер.

Новый канал (email, Telegram) добавляется отдельным классом без изменения остального кода.
"""
import logging
from typing import Protocol, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app import models

logger = logging.getLogger("app.notifications")


class NotificationChannel(Protocol):
    name: str

    async def send(self, db: AsyncSession, user: models.User, message: str) -> None: ...


class DatabaseChannel:
    """Внутреннее уведомление: запись в таблицу notifications (фиксируется вместе с транзакцией)."""

    name = "database"

    async def send(self, db: AsyncSession, user: models.User, message: str) -> None:
        db.add(models.Notification(user_id=user.id, message=message))


class EmailLogChannel:
    """Заглушка почтового шлюза: пишет письмо в лог (замените реальной отправкой)."""

    name = "email"

    async def send(self, db: AsyncSession, user: models.User, message: str) -> None:
        logger.info("EMAIL to=%s text=%s", user.email, message)


class NotificationDispatcher:
    def __init__(self, channels: Sequence[NotificationChannel]) -> None:
        self.channels = list(channels)

    async def notify(self, db: AsyncSession, user: models.User, message: str) -> None:
        """Отправляет сообщение во все каналы; сбой одного канала не мешает остальным."""
        for channel in self.channels:
            try:
                await channel.send(db, user, message)
            except Exception:
                logger.exception("Канал уведомлений %s не доставил сообщение", channel.name)


default_dispatcher = NotificationDispatcher([DatabaseChannel(), EmailLogChannel()])


def get_dispatcher() -> NotificationDispatcher:
    """FastAPI-зависимость (в тестах подменяется на заглушку)."""
    return default_dispatcher
