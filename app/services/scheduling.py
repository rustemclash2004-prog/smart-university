"""Чистая бизнес-логика без зависимостей от FastAPI и БД.

Вынесена отдельно, чтобы её можно было проверять быстрыми unit-тестами.
"""
import math
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, Iterable, List, Mapping, Tuple

ROLES = ("student", "teacher", "admin", "vice_rector")

# Заявки в этих статусах занимают оборудование (отклонённые и отменённые время не блокируют).
ACTIVE_STATUSES = ("pending", "admin_approved", "approved")

# Рабочее время лабораторий (используется при расчёте свободных слотов и статистики).
WORK_START = time(8, 0)
WORK_END = time(20, 0)

Interval = Tuple[datetime, datetime]


def utcnow() -> datetime:
    """Текущее время UTC без tzinfo (в БД хранится наивное UTC-время)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def intervals_overlap(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    """Пересекаются ли интервалы. Стык (конец одного == начало другого) пересечением не считается."""
    return start_a < end_b and start_b < end_a


def overlap_hours(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> float:
    """Длительность пересечения двух интервалов в часах (0, если не пересекаются)."""
    start, end = max(start_a, start_b), min(end_a, end_b)
    return max(0.0, (end - start).total_seconds() / 3600)


def compute_free_slots(window_start: datetime, window_end: datetime, busy: Iterable[Interval]) -> List[Interval]:
    """Возвращает свободные промежутки внутри окна [window_start, window_end] за вычетом занятых."""
    clipped = sorted(
        (max(start, window_start), min(end, window_end))
        for start, end in busy
        if intervals_overlap(start, end, window_start, window_end)
    )
    free: List[Interval] = []
    cursor = window_start
    for start, end in clipped:
        if start > cursor:
            free.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < window_end:
        free.append((cursor, window_end))
    return free


def usage_summary(
    equipment: Mapping[int, str],
    reservations: Iterable[Tuple[int, datetime, datetime]],
    range_start: datetime,
    range_end: datetime,
    hours_per_day: float,
) -> List[Dict[str, Any]]:
    """Статистика использования оборудования за период.

    reservations: (equipment_id, start, end) только подтверждённых броней.
    Доступное время = число суток периода * рабочих часов в сутки.
    """
    days = max(1, math.ceil((range_end - range_start).total_seconds() / 86400))
    available = days * hours_per_day
    counts: Dict[int, int] = {eid: 0 for eid in equipment}
    booked: Dict[int, float] = {eid: 0.0 for eid in equipment}
    for equipment_id, start, end in reservations:
        hours = overlap_hours(start, end, range_start, range_end)
        if equipment_id in counts and hours > 0:
            counts[equipment_id] += 1
            booked[equipment_id] += hours
    result: List[Dict[str, Any]] = []
    for equipment_id in sorted(equipment):
        hours = booked[equipment_id]
        result.append({
            "equipment_id": equipment_id,
            "equipment_name": equipment[equipment_id],
            "reservations_count": counts[equipment_id],
            "booked_hours": round(hours, 2),
            "available_hours": round(available, 2),
            "idle_hours": round(max(0.0, available - hours), 2),
            "utilization_percent": round(min(100.0, hours / available * 100), 1) if available else 0.0,
        })
    return result


def campus_day_window(day: date, offset_hours: int) -> Tuple[datetime, datetime]:
    """Рабочее окно дня (по времени вуза) в UTC: [WORK_START, WORK_END] минус смещение часового пояса."""
    shift = timedelta(hours=offset_hours)
    return datetime.combine(day, WORK_START) - shift, datetime.combine(day, WORK_END) - shift


def within_work_hours(start: datetime, end: datetime, offset_hours: int) -> bool:
    """Целиком ли интервал (UTC) лежит в рабочих часах одного дня по времени вуза."""
    shift = timedelta(hours=offset_hours)
    local_start, local_end = start + shift, end + shift
    if local_start.date() != local_end.date():
        return False
    return WORK_START <= local_start.time() and local_end.time() <= WORK_END
