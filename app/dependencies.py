"""Общие зависимости и вспомогательные функции для маршрутов."""
from dataclasses import dataclass
from typing import Any, Dict, Sequence, Set

from fastapi import Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from app.exceptions import UnprocessableError


@dataclass
class Pagination:
    limit: int
    offset: int


def get_pagination(
    limit: int = Query(50, ge=1, le=200, description="Сколько записей вернуть (1-200)"),
    offset: int = Query(0, ge=0, description="Сколько записей пропустить"),
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


async def paginate(db: AsyncSession, query: Select, pagination: Pagination, response: Response) -> Sequence[Any]:
    """Применяет limit/offset и кладёт общее число записей в заголовок X-Total-Count."""
    total = (await db.execute(select(func.count()).select_from(query.order_by(None).subquery()))).scalar_one()
    response.headers["X-Total-Count"] = str(total)
    result = await db.execute(query.limit(pagination.limit).offset(pagination.offset))
    return result.scalars().all()


def apply_updates(obj: Any, data: Dict[str, Any], nullable: Set[str]) -> None:
    """Применяет частичное обновление (PATCH); null запрещён для обязательных полей."""
    for key, value in data.items():
        if value is None and key not in nullable:
            raise UnprocessableError(f"Поле «{key}» нельзя очистить")
        setattr(obj, key, value)
