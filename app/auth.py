"""Авторизация: bcrypt, JWT и правила доступа (роли + владелец ресурса)."""
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Coroutine, Optional, Tuple

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.config import settings
from app.database import get_db
from app.exceptions import ForbiddenError, UnauthorizedError, UnprocessableError

ALGORITHM = "HS256"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
# Вариант без ошибки при отсутствии токена: нужен для режима «бронирование без токена»
optional_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def hash_password(password: str) -> str:
    # bcrypt учитывает только первые 72 байта пароля
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        # Например, в БД остался старый пароль в открытом виде, а не bcrypt-хеш
        return False


def create_access_token(user_id: int, role: str, expires_minutes: Optional[int] = None) -> str:
    minutes = expires_minutes if expires_minutes is not None else settings.access_token_expire_minutes
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    payload = {"sub": str(user_id), "role": role, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])


async def _user_from_token(token: str, db: AsyncSession) -> models.User:
    try:
        payload = decode_token(token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise UnauthorizedError("Не удалось проверить учётные данные") from None
    user = await db.get(models.User, user_id)
    if user is None:
        raise UnauthorizedError("Не удалось проверить учётные данные")
    return user


async def get_current_user(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)) -> models.User:
    """Аутентификация: токен обязателен."""
    return await _user_from_token(token, db)


async def get_optional_user(
    token: Optional[str] = Depends(optional_oauth2_scheme), db: AsyncSession = Depends(get_db)
) -> Optional[models.User]:
    """Токен необязателен: без него возвращается None, неверный токен даёт 401."""
    if token is None:
        return None
    return await _user_from_token(token, db)


def require_roles(*roles: str) -> Callable[..., Coroutine[Any, Any, models.User]]:
    """Авторизация по ролям (RBAC): пускает только пользователей с одной из перечисленных ролей."""

    async def checker(user: models.User = Depends(get_current_user)) -> models.User:
        if user.role not in roles:
            raise ForbiddenError("Недостаточно прав для этого действия", details={"required_roles": list(roles)})
        return user

    return checker


# ---------- Авторизация по владельцу ресурса (защита от BOLA/IDOR) ----------

def resolve_acting_user_id(current_user: Optional[models.User], requested_user_id: Optional[int]) -> int:
    """Определяет, от чьего имени выполняется действие.

    С токеном: действовать можно только от своего имени (админ может указать другого).
    Без токена: разрешено, только если REQUIRE_AUTH_FOR_RESERVATIONS=false, и нужен user_id.
    """
    if current_user is not None:
        if requested_user_id is not None and requested_user_id != current_user.id:
            if current_user.role != "admin":
                raise ForbiddenError("Нельзя действовать от имени другого пользователя")
            return requested_user_id
        return current_user.id
    if settings.require_auth_for_reservations:
        raise UnauthorizedError("Требуется токен авторизации")
    if requested_user_id is None:
        raise UnprocessableError("Укажите user_id (токен не передан)")
    return requested_user_id


def resolve_read_scope(
    current_user: Optional[models.User],
    requested_user_id: Optional[int],
    privileged: Tuple[str, ...] = ("admin",),
) -> Optional[int]:
    """Чьи данные можно читать: None означает «без ограничения по пользователю»."""
    if current_user is not None:
        if current_user.role in privileged:
            return requested_user_id
        if requested_user_id is not None and requested_user_id != current_user.id:
            raise ForbiddenError("Нельзя просматривать данные другого пользователя")
        return current_user.id
    if settings.require_auth_for_reservations:
        raise UnauthorizedError("Требуется токен авторизации")
    return requested_user_id


def ensure_can_access(
    current_user: Optional[models.User], owner_id: int, privileged: Tuple[str, ...] = ("admin",)
) -> None:
    """Проверка владения конкретным объектом (reservation и т.п.)."""
    if current_user is not None:
        if current_user.role not in privileged and current_user.id != owner_id:
            raise ForbiddenError("Нет доступа к чужому ресурсу")
    elif settings.require_auth_for_reservations:
        raise UnauthorizedError("Требуется токен авторизации")


def ensure_owner_or_admin(current_user: Optional[models.User], actor_id: int, owner_id: int) -> None:
    """Изменять объект может владелец (по токену или по user_id в открытом режиме) или администратор."""
    if current_user is not None and current_user.role == "admin":
        return
    if actor_id != owner_id:
        raise ForbiddenError("Нет доступа к чужому ресурсу")
