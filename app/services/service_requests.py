"""Обращения: установка ПО, закупка оборудования, ремонт, доступ. Согласование и исполнение."""
from typing import Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.config import settings
from app.exceptions import ConflictError, NotFoundError
from app.services import approval_flow, workflow
from app.services.notifications import NotificationDispatcher

TYPE_NAMES = {code: title for code, (title, _chain) in workflow.REQUEST_TYPES.items()}


def chain_for(request_type: str) -> Tuple[str, ...]:
    return workflow.effective_chain(workflow.REQUEST_TYPES[request_type][1], settings.require_vice_rector_approval)


def _label(item: models.ServiceRequest) -> str:
    return f"Обращение №{item.id} «{item.title}» ({TYPE_NAMES[item.request_type].lower()})"


async def create_request(
    db: AsyncSession, user: models.User, payload: schemas.ServiceRequestCreate, dispatcher: NotificationDispatcher
) -> models.ServiceRequest:
    if payload.equipment_id is not None and await db.get(models.Equipment, payload.equipment_id) is None:
        raise NotFoundError("Оборудование", payload.equipment_id)
    if payload.lab_id is not None and await db.get(models.Laboratory, payload.lab_id) is None:
        raise NotFoundError("Лаборатория", payload.lab_id)
    item = models.ServiceRequest(user_id=user.id, status=workflow.PENDING, **payload.model_dump())
    db.add(item)
    await db.flush()
    await approval_flow.notify_role(db, dispatcher, "admin", f"Новое: {_label(item)} от {user.email} ждёт вашего решения.")
    await db.commit()
    return item


async def decide_request(
    db: AsyncSession,
    item: models.ServiceRequest,
    actor: models.User,
    approve: bool,
    comment: Optional[str],
    dispatcher: NotificationDispatcher,
) -> models.ServiceRequest:
    chain = chain_for(item.request_type)
    new_status = await approval_flow.decide(
        db, subject=item, subject_type="request", chain=chain, actor=actor, approve=approve, comment=comment
    )
    owner = await db.get(models.User, item.user_id)
    reason = f" Причина: {comment}" if comment and new_status == workflow.REJECTED else ""
    if owner is not None:
        if new_status == workflow.REJECTED:
            text = f"{_label(item)} отклонено ({workflow.ROLE_TITLES[actor.role].lower()}).{reason}"
        elif new_status == workflow.APPROVED:
            text = f"{_label(item)} одобрено и передано в работу."
        else:
            text = f"{_label(item)} согласовано администратором и передано проректору на подтверждение."
        await dispatcher.notify(db, owner, text)
    if new_status == workflow.ADMIN_APPROVED:
        await approval_flow.notify_role(
            db, dispatcher, "vice_rector", f"{_label(item)} от пользователя №{item.user_id} ждёт вашего решения."
        )
    await db.commit()
    return item


async def progress_request(
    db: AsyncSession, item: models.ServiceRequest, new_status: str, resolution: Optional[str],
    dispatcher: NotificationDispatcher,
) -> models.ServiceRequest:
    allowed = {"in_progress": {"approved"}, "done": {"approved", "in_progress"}}
    if item.status not in allowed[new_status]:
        raise ConflictError(
            f"Нельзя перевести обращение из «{item.status}» в «{new_status}»", details={"current_status": item.status}
        )
    item.status = new_status
    if resolution:
        item.resolution = resolution
    owner = await db.get(models.User, item.user_id)
    if owner is not None:
        text = f"{_label(item)}: взято в работу." if new_status == "in_progress" else f"{_label(item)}: выполнено."
        if new_status == "done" and resolution:
            text += f" Итог: {resolution}"
        await dispatcher.notify(db, owner, text)
    await db.commit()
    return item


async def cancel_request(db: AsyncSession, item: models.ServiceRequest) -> models.ServiceRequest:
    if item.status not in workflow.IN_REVIEW:
        raise ConflictError(f"Нельзя отменить обращение в статусе «{item.status}»", details={"current_status": item.status})
    item.status = "cancelled"
    await db.commit()
    return item
