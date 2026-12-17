from datetime import datetime, time, timedelta
from typing import Tuple

from app.services import utcnow


def day_str(days_ahead: int = 2) -> str:
    return (utcnow() + timedelta(days=days_ahead)).date().isoformat()


def slot(days_ahead: int = 2, hour: int = 10, hours: int = 2, minute: int = 0) -> Tuple[str, str]:
    """Интервал в будущем (UTC = время вуза, т.к. в тестах смещение равно 0): (start_iso, end_iso)."""
    day = (utcnow() + timedelta(days=days_ahead)).date()
    start = datetime.combine(day, time(hour, minute))
    return start.isoformat(), (start + timedelta(hours=hours)).isoformat()
