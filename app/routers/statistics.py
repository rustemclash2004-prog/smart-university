from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas, services
from app.auth import require_roles
from app.config import settings
from app.database import get_db
from app.exceptions import BusinessRuleError

router = APIRouter(prefix="/api/v1/statistics", tags=["7. Статистика"])


@router.get(
    "/equipment-usage",
    response_model=schemas.UsageReport,
    summary="Статистика использования оборудования (только администратор)",
    description="По подтверждённым броням: число бронирований, занятые и свободные часы, загрузка в процентах.",
    responses={400: {"description": "Некорректный период"}, 403: {"description": "Недостаточно прав"}},
)
async def equipment_usage(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> schemas.UsageReport:
    shift = timedelta(hours=settings.campus_utc_offset_hours)
    campus_today = (services.utcnow() + shift).date()
    date_to = date_to or campus_today
    date_from = date_from or (date_to - timedelta(days=29))
    if date_from > date_to:
        raise BusinessRuleError("Дата начала периода позже даты окончания")
    if (date_to - date_from).days > 366:
        raise BusinessRuleError("Период не может быть длиннее 366 дней")

    range_start = datetime.combine(date_from, time.min) - shift
    range_end = datetime.combine(date_to + timedelta(days=1), time.min) - shift

    equipment = {
        row.id: row.name for row in (await db.execute(select(models.Equipment.id, models.Equipment.name))).all()
    }
    rows = (
        await db.execute(
            select(models.Reservation.equipment_id, models.Reservation.start_time, models.Reservation.end_time).where(
                models.Reservation.status == "approved",
                models.Reservation.start_time < range_end,
                models.Reservation.end_time > range_start,
            )
        )
    ).all()
    hours_per_day = (
        datetime.combine(date_from, services.WORK_END) - datetime.combine(date_from, services.WORK_START)
    ).total_seconds() / 3600
    items = services.usage_summary(equipment, [(r[0], r[1], r[2]) for r in rows], range_start, range_end, hours_per_day)
    total = round(sum(item["booked_hours"] for item in items), 2)
    average = round(sum(item["utilization_percent"] for item in items) / len(items), 1) if items else 0.0
    return schemas.UsageReport(
        date_from=date_from, date_to=date_to, items=[schemas.EquipmentUsage(**item) for item in items],
        total_booked_hours=total, average_utilization_percent=average,
    )
