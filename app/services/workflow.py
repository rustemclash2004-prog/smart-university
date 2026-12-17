"""Чистая логика многошагового согласования (без БД и HTTP).

Путь согласования (chain) — кортеж ролей по порядку. Статус `pending` означает «ждёт первого шага»,
`admin_approved` — «первый шаг пройден, ждёт второго», `approved` — «все шаги пройдены».
Поддерживаются цепочки из одного или двух шагов.
"""
from typing import Dict, List, Optional, Tuple

PENDING = "pending"
ADMIN_APPROVED = "admin_approved"
APPROVED = "approved"
REJECTED = "rejected"
IN_REVIEW = (PENDING, ADMIN_APPROVED)

ROLE_TITLES = {"admin": "Администратор", "vice_rector": "Проректор"}

# Тип обращения -> (название, путь согласования)
REQUEST_TYPES: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "software_install": ("Установка программного обеспечения", ("admin",)),
    "new_equipment": ("Приобретение нового оборудования", ("admin", "vice_rector")),
    "repair": ("Ремонт или обслуживание", ("admin",)),
    "access": ("Доступ или права", ("admin",)),
    "other": ("Другое", ("admin",)),
}

RESERVATION_CHAIN: Tuple[str, ...] = ("admin", "vice_rector")


def effective_chain(chain: Tuple[str, ...], require_vice_rector: bool) -> Tuple[str, ...]:
    """Если второй шаг отключён настройкой, роль проректора из пути убирается."""
    return tuple(role for role in chain if require_vice_rector or role != "vice_rector")


def stage_index(status: str) -> Optional[int]:
    """Номер текущего шага (с нуля) или None, если заявка не на согласовании."""
    return {PENDING: 0, ADMIN_APPROVED: 1}.get(status)


def expected_role(chain: Tuple[str, ...], status: str) -> Optional[str]:
    """Кто должен принять решение сейчас (None, если согласование завершено)."""
    index = stage_index(status)
    if index is None:
        return None
    return chain[min(index, len(chain) - 1)]


def status_after_approval(chain: Tuple[str, ...], status: str) -> str:
    """Статус после согласования на текущем шаге."""
    index = stage_index(status)
    if index is None:
        raise ValueError(f"Статус {status!r} не находится на согласовании")
    return APPROVED if index + 1 >= len(chain) else ADMIN_APPROVED


def statuses_awaiting(role: str, require_vice_rector: bool) -> List[str]:
    """Статусы, в которых заявка ждёт решения указанной роли."""
    if role == "admin":
        return [PENDING] if require_vice_rector else [PENDING, ADMIN_APPROVED]
    if role == "vice_rector":
        return [ADMIN_APPROVED] if require_vice_rector else []
    return []
