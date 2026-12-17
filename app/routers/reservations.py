from datetime import date, datetime, time, timedelta
from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.auth import (
    ensure_can_access,
    ensure_owner_or_admin,
    get_optional_user,
    require_roles,
    resolve_acting_user_id,
    resolve_read_scope,
)
from app.config import settings
from app.database import get_db
from app.dependencies import Pagination, get_pagination, paginate
from app.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.services import approval_flow, workflow
from app.services import reservations as reservation_service
from app.services.notifications import NotificationDispatcher, get_dispatcher

router = APIRouter(prefix="/api/v1/reservations", tags=["4. Бронирование"])

STATUS_PATTERN = "^(pending|admin_approved|approved|rejected|cancelled)$"
READERS = ("admin", "vice_rector")  # могут просматривать все брони


async def _get_reservation(db: AsyncSession, reservation_id: int) -> models.Reservation:
    reservation = await db.get(models.Reservation, reservation_id)
    if reservation is None:
        raise NotFoundError("Бронь", reservation_id)
    return reservation


async def _one(db: AsyncSession, reservation: models.Reservation) -> schemas.ReservationResponse:
    return (await approval_flow.reservation_out(db, [reservation], reservation_service.reservation_chain()))[0]


@router.post(
    "",
    response_model=schemas.ReservationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать заявку на бронирование",
    description=(
        "Бронирует оборудование. С токеном заявка создаётся от имени владельца токена; "
        "без токена (если это разрешено настройками) нужно указать `user_id`. "
        "Время в UTC, только в рабочие часы вуза. Пересечение с другой бронью или обслуживанием даёт 409. "
        "Заявка проходит согласование: администратор, затем проректор."
    ),
    responses={
        400: {"description": "Время в прошлом, вне рабочих часов или начало позже конца"},
        401: {"description": "Требуется токен"},
        403: {"description": "Нельзя бронировать от имени другого пользователя"},
        404: {"description": "Пользователь или оборудование не найдены"},
        409: {"description": "Оборудование занято на это время"},
    },
)
async def create_reservation(
    payload: schemas.ReservationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
) -> schemas.ReservationResponse:
    actor_id = resolve_acting_user_id(current_user, payload.user_id)
    reservation = await reservation_service.create_reservation(
        db, user_id=actor_id, equipment_id=payload.equipment_id,
        start=payload.start_time, end=payload.end_time, purpose=payload.purpose,
    )
    return await _one(db, reservation)


@router.get(
    "",
    response_model=List[schemas.ReservationResponse],
    summary="Список бронирований и история",
    description=(
        "Обычный пользователь видит только свои брони; администратор и проректор — все. "
        "Фильтры: `user_id`, `status`, `equipment_id`, `date_from`, `date_to`, "
        "`awaiting_me=true` (только заявки, ждущие решения текущего администратора или проректора). "
        "Общее число — в заголовке `X-Total-Count`."
    ),
)
async def list_reservations(
    response: Response,
    user_id: Optional[int] = None,
    status_filter: Optional[str] = Query(None, alias="status", pattern=STATUS_PATTERN),
    equipment_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    awaiting_me: bool = False,
    pagination: Pagination = Depends(get_pagination),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
) -> Sequence[schemas.ReservationResponse]:
    scope_user_id = resolve_read_scope(current_user, user_id, privileged=READERS)
    query = select(models.Reservation).order_by(models.Reservation.start_time.desc(), models.Reservation.id.desc())
    if scope_user_id is not None:
        query = query.where(models.Reservation.user_id == scope_user_id)
    if awaiting_me:
        if current_user is None:
            raise UnauthorizedError("Требуется токен авторизации")
        if current_user.role not in READERS:
            raise ForbiddenError("Фильтр доступен только администратору и проректору")
        query = query.where(
            models.Reservation.status.in_(workflow.statuses_awaiting(current_user.role, settings.require_vice_rector_approval))
        )
    elif status_filter:
        query = query.where(models.Reservation.status == status_filter)
    if equipment_id is not None:
        query = query.where(models.Reservation.equipment_id == equipment_id)
    shift = timedelta(hours=settings.campus_utc_offset_hours)
    if date_from is not None:
        query = query.where(models.Reservation.start_time >= datetime.combine(date_from, time.min) - shift)
    if date_to is not None:
        query = query.where(models.Reservation.start_time < datetime.combine(date_to + timedelta(days=1), time.min) - shift)
    items = await paginate(db, query, pagination, response)
    return await approval_flow.reservation_out(db, items, reservation_service.reservation_chain())


@router.get(
    "/{reservation_id}",
    response_model=schemas.ReservationResponse,
    summary="Бронь по ID (с журналом согласования)",
    responses={403: {"description": "Чужая бронь"}, 404: {"description": "Бронь не найдена"}},
)
async def get_reservation(
    reservation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
) -> schemas.ReservationResponse:
    reservation = await _get_reservation(db, reservation_id)
    ensure_can_access(current_user, reservation.user_id, privileged=READERS)
    return await _one(db, reservation)


@router.get(
    "/{reservation_id}/approvals",
    response_model=List[schemas.ApprovalResponse],
    summary="Журнал решений по брони",
    description="Кто, когда и какое решение принял на каждом шаге согласования.",
)
async def get_reservation_approvals(
    reservation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
) -> List[schemas.ApprovalResponse]:
    reservation = await _get_reservation(db, reservation_id)
    ensure_can_access(current_user, reservation.user_id, privileged=READERS)
    return (await approval_flow.load_history(db, "reservation", [reservation.id])).get(reservation.id, [])


@router.patch(
    "/{reservation_id}",
    response_model=schemas.ReservationResponse,
    summary="Перенести бронь на другое время",
    description="Изменённая согласованная бронь возвращается на начало согласования (статус pending).",
    responses={409: {"description": "Новое время занято или бронь нельзя изменить"}},
)
async def reschedule_reservation(
    reservation_id: int,
    payload: schemas.ReservationReschedule,
    user_id: Optional[int] = Query(None, description="Нужен только если токен не передан"),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
) -> schemas.ReservationResponse:
    actor_id = resolve_acting_user_id(current_user, user_id)
    reservation = await _get_reservation(db, reservation_id)
    ensure_owner_or_admin(current_user, actor_id, reservation.user_id)
    await reservation_service.reschedule_reservation(db, reservation, payload.start_time, payload.end_time, actor_id)
    return await _one(db, reservation)


@router.delete(
    "/{reservation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отменить бронь",
    description="Бронь не удаляется из истории, а получает статус `cancelled`; время освобождается.",
    responses={409: {"description": "Бронь уже отклонена или отменена"}},
)
async def cancel_reservation(
    reservation_id: int,
    user_id: Optional[int] = Query(None, description="Нужен только если токен не передан"),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
) -> None:
    actor_id = resolve_acting_user_id(current_user, user_id)
    reservation = await _get_reservation(db, reservation_id)
    ensure_owner_or_admin(current_user, actor_id, reservation.user_id)
    await reservation_service.cancel_reservation(db, reservation)


@router.patch(
    "/{reservation_id}/status",
    response_model=schemas.ReservationResponse,
    summary="Решение по заявке: администратор (шаг 1), затем проректор (шаг 2)",
    description=(
        "`status=approved` согласовывает заявку на вашем шаге, `rejected` отклоняет (можно указать причину в `comment`). "
        "Первый шаг принимает администратор (статус становится `admin_approved`), второй — проректор (`approved`). "
        "Если второй шаг отключён настройкой, администратор одобряет сразу. Автору приходит уведомление."
    ),
    responses={
        403: {"description": "Это решение должна принять другая роль"},
        404: {"description": "Бронь не найдена"},
        409: {"description": "Заявка уже обработана"},
    },
)
async def update_reservation_status(
    reservation_id: int,
    payload: schemas.DecisionPayload,
    db: AsyncSession = Depends(get_db),
    actor: models.User = Depends(require_roles("admin", "vice_rector")),
    dispatcher: NotificationDispatcher = Depends(get_dispatcher),
) -> schemas.ReservationResponse:
    reservation = await _get_reservation(db, reservation_id)
    await reservation_service.decide_reservation(
        db, reservation, actor, payload.status == "approved", payload.comment, dispatcher
    )
    return await _one(db, reservation)
