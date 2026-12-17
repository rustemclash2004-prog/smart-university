"""Первичная инициализация: таблицы (для SQLite/dev), справочники и первый администратор."""
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.auth import hash_password
from app.config import settings
from app.database import AsyncSessionLocal, Base, engine

logger = logging.getLogger("app.bootstrap")

EQUIPMENT_STATUSES = [
    ("available", "Доступно", True),
    ("maintenance", "На обслуживании", False),
    ("out_of_service", "Не работает", False),
]


async def ensure_reference_data(session: AsyncSession) -> None:
    """Справочник технических состояний оборудования (идемпотентно)."""
    existing = {row for row in (await session.execute(select(models.EquipmentStatus.code))).scalars().all()}
    for code, name, bookable in EQUIPMENT_STATUSES:
        if code not in existing:
            session.add(models.EquipmentStatus(code=code, name=name, is_bookable=bookable))
    await session.commit()


async def ensure_admin(session: AsyncSession) -> None:
    """Создаёт первого администратора из ADMIN_EMAIL / ADMIN_PASSWORD (если заданы и такого ещё нет)."""
    if not settings.admin_email or not settings.admin_password:
        return
    email = settings.admin_email.strip().lower()
    result = await session.execute(select(models.User).where(models.User.email == email))
    if result.scalars().first() is None:
        session.add(models.User(email=email, password_hash=hash_password(settings.admin_password), role="admin"))
        await session.commit()
        logger.info("Создан администратор %s", email)


async def init_database() -> None:
    # create_all безопасен: уже существующие таблицы (созданные Alembic) не затрагиваются
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        await ensure_reference_data(session)
        await ensure_admin(session)
