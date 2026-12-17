from datetime import date, datetime
from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas, services
from app.auth import require_roles
from app.config import settings
from app.database import get_db
from app.dependencies import Pagination, apply_updates, get_pagination, paginate
from app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.schemas import to_naive_utc

router = APIRouter(prefix="/api/v1/equipment", tags=["3. Оборудование"])
statuses_router = APIRouter(prefix="/api/v1/equipment-statuses", tags=["3. Оборудование"])


async def _get_equipment(db: AsyncSession, equipment_id: int) -> models.Equipment:
    item = await db.get(models.Equipment, equipment_id)
    if item is None:
        raise NotFoundError("Оборудование", equipment_id)
    return item


async def _validate_links(
    db: AsyncSession, lab_id: Optional[int], status_id: Optional[int], serial: Optional[str], exclude_id: Optional[int]
) -> None:
    if lab_id is not None and await db.get(models.Laboratory, lab_id) is None:
        raise NotFoundError("Лаборатория", lab_id)
    if status_id is not None and await db.get(models.EquipmentStatus, status_id) is None:
        raise NotFoundError("Статус оборудования", status_id)
    if serial:
        query = select(models.Equipment.id).where(models.Equipment.serial_number == serial)
        if exclude_id is not None:
            query = query.where(models.Equipment.id != exclude_id)
        if (await db.execute(query)).first() is not None:
            raise ConflictError("Оборудование с таким серийным номером уже существует")


@statuses_router.get(
    "", response_model=List[schemas.EquipmentStatusResponse], summary="Справочник технических состояний"
)
async def get_statuses(db: AsyncSession = Depends(get_db)) -> Sequence[models.EquipmentStatus]:
    result = await db.execute(select(models.EquipmentStatus).order_by(models.EquipmentStatus.id))
    return result.scalars().all()


@router.post(
    "",
    response_model=schemas.EquipmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Добавить оборудование (только администратор)",
    responses={403: {"description": "Недостаточно прав"}, 404: {"description": "Лаборатория или статус не найдены"}},
)
async def create_equipment(
    item: schemas.EquipmentCreate,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> models.Equipment:
    await _validate_links(db, item.lab_id, item.status_id, item.serial_number, None)
    new_item = models.Equipment(**item.model_dump())
    db.add(new_item)
    await db.commit()
    return new_item


@router.get(
    "",
    response_model=List[schemas.EquipmentResponse],
    summary="Список оборудования",
    description="Фильтры: `lab_id`, `status_id`, поиск по названию `q`. Общее число записей в заголовке `X-Total-Count`.",
)
async def get_equipment(
    response: Response,
    lab_id: Optional[int] = None,
    status_id: Optional[int] = None,
    q: Optional[str] = Query(None, description="Часть названия оборудования"),
    pagination: Pagination = Depends(get_pagination),
    db: AsyncSession = Depends(get_db),
) -> Sequence[models.Equipment]:
    query = select(models.Equipment).order_by(models.Equipment.id)
    if lab_id is not None:
        query = query.where(models.Equipment.lab_id == lab_id)
    if status_id is not None:
        query = query.where(models.Equipment.status_id == status_id)
    if q:
        query = query.where(models.Equipment.name.ilike(f"%{q}%"))
    return await paginate(db, query, pagination, response)


@router.get(
    "/available",
    response_model=List[schemas.EquipmentResponse],
    summary="Найти свободное оборудование на указанное время",
    description="Возвращает оборудование, которое не занято бронью или обслуживанием и доступно по техническому состоянию.",
    responses={400: {"description": "Некорректный интервал времени"}},
)
async def find_available_equipment(
    start: datetime = Query(..., description="Начало (UTC), например 2030-01-10T05:00:00"),
    end: datetime = Query(..., description="Окончание (UTC)"),
    lab_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
) -> Sequence[models.Equipment]:
    start, end = to_naive_utc(start), to_naive_utc(end)
    if start >= end:
        raise BusinessRuleError("Время начала должно быть раньше времени окончания")

    reserved = (
        select(models.Reservation.id)
        .where(
            and_(
                models.Reservation.equipment_id == models.Equipment.id,
                models.Reservation.status.in_(services.ACTIVE_STATUSES),
                models.Reservation.start_time < end,
                models.Reservation.end_time > start,
            )
        )
        .exists()
    )
    in_maintenance = (
        select(models.Maintenance.id)
        .where(
            and_(
                models.Maintenance.equipment_id == models.Equipment.id,
                models.Maintenance.start_time < end,
                models.Maintenance.end_time > start,
            )
        )
        .exists()
    )
    bookable_ids = select(models.EquipmentStatus.id).where(models.EquipmentStatus.is_bookable.is_(True))
    query = (
        select(models.Equipment)
        .where(~reserved, ~in_maintenance)
        .where(or_(models.Equipment.status_id.is_(None), models.Equipment.status_id.in_(bookable_ids)))
        .order_by(models.Equipment.id)
    )
    if lab_id is not None:
        query = query.where(models.Equipment.lab_id == lab_id)
    return (await db.execute(query)).scalars().all()


@router.get("/{equipment_id}", response_model=schemas.EquipmentResponse, summary="Оборудование по ID")
async def get_one_equipment(equipment_id: int, db: AsyncSession = Depends(get_db)) -> models.Equipment:
    return await _get_equipment(db, equipment_id)


@router.get(
    "/{equipment_id}/availability",
    response_model=schemas.AvailabilityResponse,
    summary="Занятое и свободное время оборудования на дату",
    description="Показывает занятые интервалы и свободные слоты в рабочие часы (08:00-20:00 по времени вуза). Времена в ответе в UTC.",
    responses={404: {"description": "Оборудование не найдено"}},
)
async def get_availability(
    equipment_id: int,
    day: date = Query(..., alias="date", description="Дата в формате YYYY-MM-DD (по времени вуза)"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_equipment(db, equipment_id)
    day_start, day_end = services.campus_day_window(day, settings.campus_utc_offset_hours)

    reservations = (
        await db.execute(
            select(models.Reservation)
            .where(
                models.Reservation.equipment_id == equipment_id,
                models.Reservation.status.in_(services.ACTIVE_STATUSES),
                models.Reservation.start_time < day_end,
                models.Reservation.end_time > day_start,
            )
            .order_by(models.Reservation.start_time)
        )
    ).scalars().all()
    maintenance = (
        await db.execute(
            select(models.Maintenance)
            .where(
                models.Maintenance.equipment_id == equipment_id,
                models.Maintenance.start_time < day_end,
                models.Maintenance.end_time > day_start,
            )
            .order_by(models.Maintenance.start_time)
        )
    ).scalars().all()

    busy = [{"start": r.start_time, "end": r.end_time, "status": r.status} for r in reservations]
    busy += [{"start": m.start_time, "end": m.end_time, "status": "maintenance"} for m in maintenance]
    busy.sort(key=lambda slot: slot["start"])
    free = services.compute_free_slots(day_start, day_end, [(slot["start"], slot["end"]) for slot in busy])
    return {
        "equipment_id": equipment_id,
        "day": day,
        "utc_offset_hours": settings.campus_utc_offset_hours,
        "work_start": services.WORK_START,
        "work_end": services.WORK_END,
        "busy": busy,
        "free": [{"start": start, "end": end} for start, end in free],
    }


@router.patch(
    "/{equipment_id}",
    response_model=schemas.EquipmentResponse,
    summary="Изменить оборудование (только администратор)",
)
async def update_equipment(
    equipment_id: int,
    payload: schemas.EquipmentUpdate,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> models.Equipment:
    item = await _get_equipment(db, equipment_id)
    data = payload.model_dump(exclude_unset=True)
    apply_updates(item, data, nullable={"description", "serial_number", "lab_id", "status_id"})
    await _validate_links(db, item.lab_id, item.status_id, item.serial_number, item.id)
    await db.commit()
    return item


@router.delete(
    "/{equipment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить оборудование (только администратор)",
    responses={409: {"description": "У оборудования есть бронирования"}},
)
async def delete_equipment(
    equipment_id: int,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> None:
    item = await _get_equipment(db, equipment_id)
    used = await db.execute(select(models.Reservation.id).where(models.Reservation.equipment_id == equipment_id).limit(1))
    if used.first() is not None:
        raise ConflictError("Нельзя удалить оборудование, у которого есть бронирования")
    await db.execute(delete(models.Maintenance).where(models.Maintenance.equipment_id == equipment_id))
    await db.delete(item)
    await db.commit()
