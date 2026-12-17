from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.auth import get_optional_user, require_roles, resolve_read_scope
from app.database import get_db
from app.dependencies import Pagination, get_pagination, paginate
from app.exceptions import NotFoundError

router = APIRouter(prefix="/api/v1/notifications", tags=["5. Уведомления"])


@router.post(
    "",
    response_model=schemas.NotificationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Отправить уведомление (только администратор)",
    responses={403: {"description": "Недостаточно прав"}, 404: {"description": "Пользователь не найден"}},
)
async def create_notification(
    notification: schemas.NotificationCreate,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> models.Notification:
    if await db.get(models.User, notification.user_id) is None:
        raise NotFoundError("Пользователь", notification.user_id)
    new_notification = models.Notification(user_id=notification.user_id, message=notification.message)
    db.add(new_notification)
    await db.commit()
    return new_notification


@router.get(
    "",
    response_model=List[schemas.NotificationResponse],
    summary="Уведомления",
    description="Пользователь с токеном видит свои уведомления, администратор — все (или по `user_id`).",
)
async def get_notifications(
    response: Response,
    user_id: Optional[int] = None,
    pagination: Pagination = Depends(get_pagination),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
) -> Sequence[models.Notification]:
    scope_user_id = resolve_read_scope(current_user, user_id)
    query = select(models.Notification).order_by(models.Notification.id.desc())
    if scope_user_id is not None:
        query = query.where(models.Notification.user_id == scope_user_id)
    return await paginate(db, query, pagination, response)
