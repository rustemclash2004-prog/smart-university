from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.auth import get_current_user, require_roles
from app.database import get_db
from app.dependencies import Pagination, apply_updates, get_pagination, paginate
from app.exceptions import ConflictError, NotFoundError

router = APIRouter(prefix="/api/v1/laboratories", tags=["2. Лаборатории"])


async def _get_lab(db: AsyncSession, lab_id: int) -> models.Laboratory:
    lab = await db.get(models.Laboratory, lab_id)
    if lab is None:
        raise NotFoundError("Лаборатория", lab_id)
    return lab


async def _ensure_unique(db: AsyncSession, name: str, room: str, exclude_id: Optional[int] = None) -> None:
    query = select(models.Laboratory.id).where(
        models.Laboratory.name == name, models.Laboratory.room_number == room
    )
    if exclude_id is not None:
        query = query.where(models.Laboratory.id != exclude_id)
    if (await db.execute(query)).first() is not None:
        raise ConflictError("Лаборатория с таким названием и номером кабинета уже существует")


@router.post(
    "",
    response_model=schemas.LaboratoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Добавить лабораторию (только администратор)",
    responses={403: {"description": "Недостаточно прав"}, 409: {"description": "Такая лаборатория уже есть"}},
)
async def create_laboratory(
    lab: schemas.LaboratoryCreate,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> models.Laboratory:
    await _ensure_unique(db, lab.name, lab.room_number)
    new_lab = models.Laboratory(**lab.model_dump())
    db.add(new_lab)
    await db.commit()
    return new_lab


@router.get("", response_model=List[schemas.LaboratoryResponse], summary="Список лабораторий")
async def get_laboratories(
    response: Response,
    q: Optional[str] = None,
    pagination: Pagination = Depends(get_pagination),
    db: AsyncSession = Depends(get_db),
) -> Sequence[models.Laboratory]:
    query = select(models.Laboratory).order_by(models.Laboratory.id)
    if q:
        query = query.where(models.Laboratory.name.ilike(f"%{q}%"))
    return await paginate(db, query, pagination, response)


@router.get("/{lab_id}", response_model=schemas.LaboratoryResponse, summary="Лаборатория по ID")
async def get_laboratory(lab_id: int, db: AsyncSession = Depends(get_db)) -> models.Laboratory:
    return await _get_lab(db, lab_id)


@router.patch(
    "/{lab_id}",
    response_model=schemas.LaboratoryResponse,
    summary="Изменить лабораторию (только администратор)",
)
async def update_laboratory(
    lab_id: int,
    payload: schemas.LaboratoryUpdate,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> models.Laboratory:
    lab = await _get_lab(db, lab_id)
    data = payload.model_dump(exclude_unset=True)
    apply_updates(lab, data, nullable={"description"})
    await _ensure_unique(db, lab.name, lab.room_number, exclude_id=lab.id)
    await db.commit()
    return lab


@router.delete(
    "/{lab_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить лабораторию (только администратор)",
    responses={409: {"description": "В лаборатории есть оборудование"}},
)
async def delete_laboratory(
    lab_id: int,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> None:
    lab = await _get_lab(db, lab_id)
    has_equipment = await db.execute(select(models.Equipment.id).where(models.Equipment.lab_id == lab_id).limit(1))
    if has_equipment.first() is not None:
        raise ConflictError("Нельзя удалить лабораторию, в которой есть оборудование")
    await db.execute(delete(models.laboratory_managers).where(models.laboratory_managers.c.laboratory_id == lab_id))
    await db.delete(lab)
    await db.commit()


# ---------- Ответственные за лабораторию (связь M:N) ----------

@router.get(
    "/{lab_id}/managers",
    response_model=List[schemas.UserResponse],
    summary="Ответственные за лабораторию",
)
async def get_managers(
    lab_id: int, db: AsyncSession = Depends(get_db), user: models.User = Depends(get_current_user)
) -> Sequence[models.User]:
    await _get_lab(db, lab_id)
    result = await db.execute(
        select(models.User)
        .join(models.laboratory_managers, models.laboratory_managers.c.user_id == models.User.id)
        .where(models.laboratory_managers.c.laboratory_id == lab_id)
        .order_by(models.User.id)
    )
    return result.scalars().all()


@router.put(
    "/{lab_id}/managers/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Назначить ответственного (только администратор)",
)
async def add_manager(
    lab_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> None:
    await _get_lab(db, lab_id)
    if await db.get(models.User, user_id) is None:
        raise NotFoundError("Пользователь", user_id)
    link = await db.execute(
        select(models.laboratory_managers.c.user_id).where(
            models.laboratory_managers.c.laboratory_id == lab_id, models.laboratory_managers.c.user_id == user_id
        )
    )
    if link.first() is None:
        await db.execute(insert(models.laboratory_managers).values(laboratory_id=lab_id, user_id=user_id))
        await db.commit()


@router.delete(
    "/{lab_id}/managers/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Снять ответственного (только администратор)",
)
async def remove_manager(
    lab_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> None:
    await _get_lab(db, lab_id)
    result = await db.execute(
        delete(models.laboratory_managers).where(
            models.laboratory_managers.c.laboratory_id == lab_id, models.laboratory_managers.c.user_id == user_id
        )
    )
    if result.rowcount == 0:  # type: ignore[attr-defined]
        raise NotFoundError("Назначение ответственного", user_id)
    await db.commit()
