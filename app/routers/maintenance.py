from typing import List, Sequence

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.auth import require_roles
from app.database import get_db
from app.exceptions import NotFoundError
from app.services import reservations as reservation_service

router = APIRouter(tags=["6. Обслуживание оборудования"])


@router.post(
    "/api/v1/equipment/{equipment_id}/maintenance",
    response_model=schemas.MaintenanceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Запланировать обслуживание (только администратор)",
    description="В это время оборудование нельзя бронировать. Если на этот период уже есть брони, вернётся 409.",
    responses={404: {"description": "Оборудование не найдено"}, 409: {"description": "Есть пересекающиеся брони"}},
)
async def create_maintenance(
    equipment_id: int,
    payload: schemas.MaintenanceCreate,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> models.Maintenance:
    return await reservation_service.create_maintenance(
        db, equipment_id=equipment_id, start=payload.start_time, end=payload.end_time,
        description=payload.description, created_by=admin.id,
    )


@router.get(
    "/api/v1/equipment/{equipment_id}/maintenance",
    response_model=List[schemas.MaintenanceResponse],
    summary="Плановое обслуживание оборудования",
)
async def get_maintenance(equipment_id: int, db: AsyncSession = Depends(get_db)) -> Sequence[models.Maintenance]:
    if await db.get(models.Equipment, equipment_id) is None:
        raise NotFoundError("Оборудование", equipment_id)
    result = await db.execute(
        select(models.Maintenance).where(models.Maintenance.equipment_id == equipment_id).order_by(models.Maintenance.start_time)
    )
    return result.scalars().all()


@router.delete(
    "/api/v1/maintenance/{maintenance_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отменить обслуживание (только администратор)",
)
async def delete_maintenance(
    maintenance_id: int,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> None:
    record = await db.get(models.Maintenance, maintenance_id)
    if record is None:
        raise NotFoundError("Запись об обслуживании", maintenance_id)
    await db.delete(record)
    await db.commit()
