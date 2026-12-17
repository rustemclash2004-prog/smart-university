"""Бизнес-логика бронирования.

Защита от двойного бронирования работает на трёх уровнях:
1. asyncio-блокировка на оборудование (в пределах одного процесса);
2. SELECT ... FOR UPDATE строки оборудования в транзакции (PostgreSQL, между процессами);
3. EXCLUDE-ограничение в PostgreSQL (миграция 0003) как последний рубеж.
"""
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.config import settings
from app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.services import approval_flow, workflow
from app.services.notifications import NotificationDispatcher
from app.services.scheduling import ACTIVE_STATUSES, utcnow, within_work_hours


class _KeyedLocks:
    """Блокировки по ключу; привязаны к текущему event loop (безопасно для тестов)."""

    def __init__(self) -> None:
        self._locks: Dict[int, Tuple[asyncio.AbstractEventLoop, asyncio.Lock]] = {}

    def get(self, key: int) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        entry = self._locks.get(key)
        if entry is None or entry[0] is not loop:
            entry = (loop, asyncio.Lock())
            self._locks[key] = entry
        return entry[1]


_equipment_locks = _KeyedLocks()


def validate_interval(start: datetime, end: datetime) -> None:
    if start >= end:
        raise BusinessRuleError("Время начала должно быть раньше времени окончания")
    if start < utcnow():
        raise BusinessRuleError("Нельзя бронировать оборудование на прошедшее время")
    if not within_work_hours(start, end, settings.campus_utc_offset_hours):
        raise BusinessRuleError(
            "Бронирование возможно только в рабочие часы (08:00-20:00) в пределах одного дня"
        )


async def _find_conflict(
    db: AsyncSession, equipment_id: int, start: datetime, end: datetime, exclude_id: Optional[int] = None
) -> Optional[Tuple[str, int]]:
    """Ищет пересечение с активной бронью или обслуживанием: начало < чужой_конец И конец > чужое_начало."""
    query = select(models.Reservation.id).where(
        and_(
            models.Reservation.equipment_id == equipment_id,
            models.Reservation.status.in_(ACTIVE_STATUSES),
            models.Reservation.start_time < end,
            models.Reservation.end_time > start,
        )
    )
    if exclude_id is not None:
        query = query.where(models.Reservation.id != exclude_id)
    row = (await db.execute(query.limit(1))).first()
    if row is not None:
        return "reservation", row[0]

    maintenance = await db.execute(
        select(models.Maintenance.id)
        .where(
            and_(
                models.Maintenance.equipment_id == equipment_id,
                models.Maintenance.start_time < end,
                models.Maintenance.end_time > start,
            )
        )
        .limit(1)
    )
    row = maintenance.first()
    return ("maintenance", row[0]) if row is not None else None


async def _lock_equipment(db: AsyncSession, equipment_id: int) -> models.Equipment:
    """Блокирует строку оборудования до конца транзакции (FOR UPDATE; в SQLite игнорируется)."""
    result = await db.execute(
        select(models.Equipment).where(models.Equipment.id == equipment_id).with_for_update()
    )
    equipment = result.scalars().first()
    if equipment is None:
        raise NotFoundError("Оборудование", equipment_id)
    return equipment


async def _ensure_bookable(db: AsyncSession, equipment: models.Equipment) -> None:
    if equipment.status_id is None:
        return
    status = await db.get(models.EquipmentStatus, equipment.status_id)
    if status is not None and not status.is_bookable:
        raise ConflictError(
            "Оборудование сейчас недоступно для бронирования", details={"equipment_status": status.code}
        )


def _conflict_error(conflict: Tuple[str, int]) -> ConflictError:
    kind, conflict_id = conflict
    what = "техническим обслуживанием" if kind == "maintenance" else "другой бронью"
    return ConflictError(
        f"Это время уже занято {what}", details={"conflict_with": kind, "conflict_id": conflict_id}
    )


async def create_reservation(
    db: AsyncSession,
    *,
    user_id: int,
    equipment_id: int,
    start: datetime,
    end: datetime,
    purpose: Optional[str] = None,
) -> models.Reservation:
    validate_interval(start, end)
    if await db.get(models.User, user_id) is None:
        raise NotFoundError("Пользователь", user_id)

    async with _equipment_locks.get(equipment_id):
        equipment = await _lock_equipment(db, equipment_id)
        await _ensure_bookable(db, equipment)
        conflict = await _find_conflict(db, equipment_id, start, end)
        if conflict is not None:
            raise _conflict_error(conflict)
        reservation = models.Reservation(
            user_id=user_id, equipment_id=equipment_id, start_time=start, end_time=end,
            purpose=purpose, status="pending",
        )
        db.add(reservation)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise ConflictError("Это время уже занято другой бронью") from None
    return reservation


async def reschedule_reservation(
    db: AsyncSession, reservation: models.Reservation, start: datetime, end: datetime, actor_id: int
) -> models.Reservation:
    if reservation.status not in ACTIVE_STATUSES:
        raise ConflictError(f"Нельзя изменить заявку в статусе «{reservation.status}»")
    validate_interval(start, end)

    async with _equipment_locks.get(reservation.equipment_id):
        await _lock_equipment(db, reservation.equipment_id)
        conflict = await _find_conflict(db, reservation.equipment_id, start, end, exclude_id=reservation.id)
        if conflict is not None:
            raise _conflict_error(conflict)
        reservation.start_time = start
        reservation.end_time = end
        if reservation.status != "pending":
            # изменение уже согласованной брони требует пройти согласование заново
            reservation.status = "pending"
            approval_flow.log_reset(
                db, subject_type="reservation", subject_id=reservation.id, actor_id=actor_id,
                comment="Время изменено, согласование начато заново",
            )
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise ConflictError("Это время уже занято другой бронью") from None
    return reservation


async def cancel_reservation(db: AsyncSession, reservation: models.Reservation) -> models.Reservation:
    if reservation.status not in ACTIVE_STATUSES:
        raise ConflictError(f"Нельзя отменить заявку в статусе «{reservation.status}»")
    reservation.status = "cancelled"
    await db.commit()
    return reservation


async def decide_reservation(
    db: AsyncSession,
    reservation: models.Reservation,
    actor: models.User,
    approve: bool,
    comment: Optional[str],
    dispatcher: NotificationDispatcher,
) -> models.Reservation:
    """Решение на текущем шаге согласования (администратор, затем проректор) + уведомления."""
    chain = reservation_chain()
    new_status = await approval_flow.decide(
        db, subject=reservation, subject_type="reservation", chain=chain, actor=actor, approve=approve, comment=comment
    )
    user = await db.get(models.User, reservation.user_id)
    equipment = await db.get(models.Equipment, reservation.equipment_id)
    if user is not None and equipment is not None:
        local_start = reservation.start_time + timedelta(hours=settings.campus_utc_offset_hours)
        what = f"Ваша заявка №{reservation.id} на «{equipment.name}» ({local_start:%d.%m.%Y %H:%M})"
        if new_status == "rejected":
            reason = f" Причина: {comment}" if comment else ""
            text = f"{what} отклонена ({workflow.ROLE_TITLES[actor.role].lower()}).{reason}"
        elif new_status == "approved":
            text = f"{what} одобрена."
        else:
            text = f"{what} согласована администратором и передана проректору на подтверждение."
        await dispatcher.notify(db, user, text)
        if new_status == "admin_approved":
            await approval_flow.notify_role(
                db, dispatcher, "vice_rector",
                f"Бронь №{reservation.id} на «{equipment.name}» ({local_start:%d.%m.%Y %H:%M}) от {user.email} ждёт вашего решения.",
            )
    await db.commit()
    return reservation


def reservation_chain() -> Tuple[str, ...]:
    return workflow.effective_chain(workflow.RESERVATION_CHAIN, settings.require_vice_rector_approval)


async def create_maintenance(
    db: AsyncSession,
    *,
    equipment_id: int,
    start: datetime,
    end: datetime,
    description: Optional[str],
    created_by: Optional[int],
) -> models.Maintenance:
    if start >= end:
        raise BusinessRuleError("Время начала должно быть раньше времени окончания")

    async with _equipment_locks.get(equipment_id):
        await _lock_equipment(db, equipment_id)
        clash = await db.execute(
            select(models.Reservation.id)
            .where(
                and_(
                    models.Reservation.equipment_id == equipment_id,
                    models.Reservation.status.in_(ACTIVE_STATUSES),
                    models.Reservation.start_time < end,
                    models.Reservation.end_time > start,
                )
            )
            .limit(1)
        )
        row = clash.first()
        if row is not None:
            raise ConflictError(
                "На это время уже есть брони: сначала отклоните или отмените их",
                details={"conflict_with": "reservation", "conflict_id": row[0]},
            )
        record = models.Maintenance(
            equipment_id=equipment_id, start_time=start, end_time=end,
            description=description, created_by=created_by,
        )
        db.add(record)
        await db.commit()
    return record
