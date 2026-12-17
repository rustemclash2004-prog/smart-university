"""Согласование с журналом решений: общая механика для броней и обращений."""
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.config import settings
from app.exceptions import ConflictError, ForbiddenError
from app.services import workflow
from app.services.notifications import NotificationDispatcher


async def decide(
    db: AsyncSession,
    *,
    subject: Any,
    subject_type: str,
    chain: Tuple[str, ...],
    actor: models.User,
    approve: bool,
    comment: Optional[str],
) -> str:
    """Применяет решение актора на текущем шаге; возвращает новый статус (без commit)."""
    if subject.status not in workflow.IN_REVIEW:
        raise ConflictError("Заявка уже обработана", details={"current_status": subject.status})
    role = workflow.expected_role(chain, subject.status)
    if role is None or actor.role != role:
        title = workflow.ROLE_TITLES.get(role or "", "другой сотрудник")
        raise ForbiddenError(
            f"Сейчас это решение должен принять: {title.lower()}",
            details={"required_role": role, "your_role": actor.role},
        )
    step = (workflow.stage_index(subject.status) or 0) + 1
    new_status = workflow.status_after_approval(chain, subject.status) if approve else workflow.REJECTED
    subject.status = new_status
    db.add(
        models.Approval(
            subject_type=subject_type, subject_id=subject.id, step=step, role=role,
            action="approved" if approve else "rejected", decided_by=actor.id, comment=comment or None,
        )
    )
    return new_status


def log_reset(db: AsyncSession, *, subject_type: str, subject_id: int, actor_id: int, comment: str) -> None:
    """Запись о том, что согласование началось заново (например, после переноса брони)."""
    db.add(
        models.Approval(
            subject_type=subject_type, subject_id=subject_id, step=0, role="system",
            action="reset", decided_by=actor_id, comment=comment,
        )
    )


async def notify_role(db: AsyncSession, dispatcher: NotificationDispatcher, role: str, message: str) -> None:
    """Отправляет уведомление всем пользователям с указанной ролью."""
    users = (await db.execute(select(models.User).where(models.User.role == role))).scalars().all()
    for user in users:
        await dispatcher.notify(db, user, message)


async def load_history(db: AsyncSession, subject_type: str, ids: Sequence[int]) -> Dict[int, List[schemas.ApprovalResponse]]:
    """Журнал решений по набору объектов (только записи после последнего «reset»)."""
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(models.Approval, models.User.email)
            .join(models.User, models.User.id == models.Approval.decided_by, isouter=True)
            .where(models.Approval.subject_type == subject_type, models.Approval.subject_id.in_(list(ids)))
            .order_by(models.Approval.id)
        )
    ).all()
    grouped: Dict[int, List[schemas.ApprovalResponse]] = {}
    for approval, email in rows:
        entries = grouped.setdefault(approval.subject_id, [])
        if approval.action == "reset":
            entries.clear()
            continue
        item = schemas.ApprovalResponse.model_validate(approval)
        entries.append(item.model_copy(update={"decided_by_email": email}))
    return grouped


async def _emails(db: AsyncSession, user_ids: Sequence[int]) -> Dict[int, str]:
    if not user_ids:
        return {}
    rows = (await db.execute(select(models.User.id, models.User.email).where(models.User.id.in_(list(set(user_ids)))))).all()
    return {row[0]: row[1] for row in rows}


async def reservation_out(db: AsyncSession, items: Sequence[models.Reservation], chain: Tuple[str, ...]) -> List[schemas.ReservationResponse]:
    history = await load_history(db, "reservation", [r.id for r in items])
    emails = await _emails(db, [r.user_id for r in items])
    result = []
    for reservation in items:
        base = schemas.ReservationResponse.model_validate(reservation)
        result.append(
            base.model_copy(update={
                "user_email": emails.get(reservation.user_id),
                "awaiting_role": workflow.expected_role(chain, reservation.status),
                "approvals": history.get(reservation.id, []),
            })
        )
    return result


async def request_out(db: AsyncSession, items: Sequence[models.ServiceRequest]) -> List[schemas.ServiceRequestResponse]:
    history = await load_history(db, "request", [r.id for r in items])
    emails = await _emails(db, [r.user_id for r in items])
    result = []
    for item in items:
        chain = workflow.effective_chain(
            workflow.REQUEST_TYPES[item.request_type][1], settings.require_vice_rector_approval
        )
        base = schemas.ServiceRequestResponse.model_validate(item)
        result.append(
            base.model_copy(update={
                "user_email": emails.get(item.user_id),
                "awaiting_role": workflow.expected_role(chain, item.status),
                "approvals": history.get(item.id, []),
            })
        )
    return result
