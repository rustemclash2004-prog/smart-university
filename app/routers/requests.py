from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.auth import ensure_can_access, get_current_user, require_roles
from app.config import settings
from app.database import get_db
from app.dependencies import Pagination, get_pagination, paginate
from app.exceptions import ForbiddenError, NotFoundError
from app.services import approval_flow, service_requests, workflow
from app.services.notifications import NotificationDispatcher, get_dispatcher

router = APIRouter(prefix="/api/v1/requests", tags=["8. Обращения (ПО, оборудование и др.)"])

READERS = ("admin", "vice_rector")


async def _get(db: AsyncSession, request_id: int) -> models.ServiceRequest:
    item = await db.get(models.ServiceRequest, request_id)
    if item is None:
        raise NotFoundError("Обращение", request_id)
    return item


async def _one(db: AsyncSession, item: models.ServiceRequest) -> schemas.ServiceRequestResponse:
    return (await approval_flow.request_out(db, [item]))[0]


@router.get(
    "/types",
    response_model=List[schemas.RequestTypeInfo],
    summary="Типы обращений и путь согласования",
    description="Для каждого типа показывает, кто и в каком порядке должен согласовать обращение.",
)
async def request_types() -> List[schemas.RequestTypeInfo]:
    return [
        schemas.RequestTypeInfo(code=code, title=title, chain=list(service_requests.chain_for(code)))
        for code, (title, _chain) in workflow.REQUEST_TYPES.items()
    ]


@router.post(
    "",
    response_model=schemas.ServiceRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Подать обращение",
    description=(
        "Заявка на установку программы, закупку нового оборудования, ремонт, доступ и т.п. "
        "Администраторы получают уведомление; дальше обращение проходит согласование по пути своего типа."
    ),
    responses={401: {"description": "Требуется токен"}, 404: {"description": "Оборудование или лаборатория не найдены"}},
)
async def create_request(
    payload: schemas.ServiceRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    dispatcher: NotificationDispatcher = Depends(get_dispatcher),
) -> schemas.ServiceRequestResponse:
    item = await service_requests.create_request(db, current_user, payload, dispatcher)
    return await _one(db, item)


@router.get(
    "",
    response_model=List[schemas.ServiceRequestResponse],
    summary="Список обращений",
    description=(
        "Пользователь видит свои обращения; администратор и проректор — все. "
        "Фильтры: `status`, `request_type`, `user_id`, `awaiting_me=true` (ждут решения текущего пользователя)."
    ),
)
async def list_requests(
    response: Response,
    status_filter: Optional[str] = Query(
        None, alias="status", pattern="^(pending|admin_approved|approved|rejected|in_progress|done|cancelled)$"
    ),
    request_type: Optional[str] = Query(None, pattern="^(software_install|new_equipment|repair|access|other)$"),
    user_id: Optional[int] = None,
    awaiting_me: bool = False,
    pagination: Pagination = Depends(get_pagination),
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> Sequence[schemas.ServiceRequestResponse]:
    query = select(models.ServiceRequest).order_by(models.ServiceRequest.id.desc())
    if current_user.role not in READERS:
        if user_id is not None and user_id != current_user.id:
            raise ForbiddenError("Нельзя просматривать обращения другого пользователя")
        if awaiting_me:
            raise ForbiddenError("Фильтр доступен только администратору и проректору")
        query = query.where(models.ServiceRequest.user_id == current_user.id)
    elif user_id is not None:
        query = query.where(models.ServiceRequest.user_id == user_id)
    if awaiting_me:
        query = query.where(
            models.ServiceRequest.status.in_(workflow.statuses_awaiting(current_user.role, settings.require_vice_rector_approval))
        )
    elif status_filter:
        query = query.where(models.ServiceRequest.status == status_filter)
    if request_type:
        query = query.where(models.ServiceRequest.request_type == request_type)
    items = await paginate(db, query, pagination, response)
    return await approval_flow.request_out(db, items)


@router.get(
    "/{request_id}",
    response_model=schemas.ServiceRequestResponse,
    summary="Обращение по ID (с журналом согласования)",
    responses={403: {"description": "Чужое обращение"}, 404: {"description": "Обращение не найдено"}},
)
async def get_request(
    request_id: int, db: AsyncSession = Depends(get_db), current_user: models.User = Depends(get_current_user)
) -> schemas.ServiceRequestResponse:
    item = await _get(db, request_id)
    ensure_can_access(current_user, item.user_id, privileged=READERS)
    return await _one(db, item)


@router.get("/{request_id}/approvals", response_model=List[schemas.ApprovalResponse], summary="Журнал решений по обращению")
async def get_request_approvals(
    request_id: int, db: AsyncSession = Depends(get_db), current_user: models.User = Depends(get_current_user)
) -> List[schemas.ApprovalResponse]:
    item = await _get(db, request_id)
    ensure_can_access(current_user, item.user_id, privileged=READERS)
    return (await approval_flow.load_history(db, "request", [item.id])).get(item.id, [])


@router.patch(
    "/{request_id}/decision",
    response_model=schemas.ServiceRequestResponse,
    summary="Решение по обращению: администратор, затем (для закупок) проректор",
    responses={403: {"description": "Это решение должна принять другая роль"}, 409: {"description": "Обращение уже обработано"}},
)
async def decide_request(
    request_id: int,
    payload: schemas.DecisionPayload,
    db: AsyncSession = Depends(get_db),
    actor: models.User = Depends(require_roles("admin", "vice_rector")),
    dispatcher: NotificationDispatcher = Depends(get_dispatcher),
) -> schemas.ServiceRequestResponse:
    item = await _get(db, request_id)
    await service_requests.decide_request(db, item, actor, payload.status == "approved", payload.comment, dispatcher)
    return await _one(db, item)


@router.patch(
    "/{request_id}/progress",
    response_model=schemas.ServiceRequestResponse,
    summary="Ход выполнения: в работе или выполнено (только администратор)",
    description="Доступно после одобрения. `resolution` — итог для заявителя (что сделано).",
    responses={409: {"description": "Недопустимый переход статуса"}},
)
async def progress_request(
    request_id: int,
    payload: schemas.ProgressPayload,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
    dispatcher: NotificationDispatcher = Depends(get_dispatcher),
) -> schemas.ServiceRequestResponse:
    item = await _get(db, request_id)
    await service_requests.progress_request(db, item, payload.status, payload.resolution, dispatcher)
    return await _one(db, item)


@router.delete(
    "/{request_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отменить обращение (автор или администратор)",
    responses={409: {"description": "Обращение уже рассмотрено"}},
)
async def cancel_request(
    request_id: int, db: AsyncSession = Depends(get_db), current_user: models.User = Depends(get_current_user)
) -> None:
    item = await _get(db, request_id)
    if current_user.role != "admin" and current_user.id != item.user_id:
        raise ForbiddenError("Нет доступа к чужому ресурсу")
    await service_requests.cancel_request(db, item)
