from typing import List, Sequence

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.auth import get_current_user, hash_password, require_roles
from app.database import get_db
from app.dependencies import Pagination, get_pagination, paginate
from app.exceptions import ConflictError, NotFoundError

router = APIRouter(prefix="/api/v1/users", tags=["1. Пользователи"])


@router.post(
    "",
    response_model=schemas.UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Регистрация нового пользователя",
    description="Создаёт пользователя с ролью student или teacher. Роль admin при регистрации недоступна.",
    responses={409: {"description": "Email уже зарегистрирован"}, 422: {"description": "Некорректные данные"}},
)
async def create_user(user: schemas.UserCreate, db: AsyncSession = Depends(get_db)) -> models.User:
    existing = await db.execute(select(models.User.id).where(models.User.email == user.email))
    if existing.first() is not None:
        raise ConflictError("Пользователь с таким email уже зарегистрирован")
    new_user = models.User(email=user.email, password_hash=hash_password(user.password), role=user.role)
    db.add(new_user)
    await db.commit()
    return new_user


@router.get("/me", response_model=schemas.UserResponse, summary="Текущий пользователь")
async def get_me(current_user: models.User = Depends(get_current_user)) -> models.User:
    return current_user


@router.get("/me/profile", response_model=schemas.UserProfileResponse, summary="Мой профиль (связь 1:1)")
async def get_my_profile(
    db: AsyncSession = Depends(get_db), current_user: models.User = Depends(get_current_user)
) -> models.UserProfile:
    result = await db.execute(select(models.UserProfile).where(models.UserProfile.user_id == current_user.id))
    profile = result.scalars().first()
    if profile is None:
        raise NotFoundError("Профиль", current_user.id)
    return profile


@router.put("/me/profile", response_model=schemas.UserProfileResponse, summary="Создать или заменить мой профиль")
async def put_my_profile(
    payload: schemas.UserProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> models.UserProfile:
    result = await db.execute(select(models.UserProfile).where(models.UserProfile.user_id == current_user.id))
    profile = result.scalars().first()
    if profile is None:
        profile = models.UserProfile(user_id=current_user.id, full_name=payload.full_name)
        db.add(profile)
    profile.full_name = payload.full_name
    profile.department = payload.department
    profile.phone = payload.phone
    await db.commit()
    return profile


@router.get(
    "",
    response_model=List[schemas.UserResponse],
    summary="Список пользователей (только администратор)",
    responses={401: {"description": "Нет токена"}, 403: {"description": "Недостаточно прав"}},
)
async def get_users(
    response: Response,
    pagination: Pagination = Depends(get_pagination),
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> Sequence[models.User]:
    return await paginate(db, select(models.User).order_by(models.User.id), pagination, response)


@router.patch(
    "/{user_id}/role",
    response_model=schemas.UserResponse,
    summary="Изменить роль пользователя (только администратор)",
    responses={404: {"description": "Пользователь не найден"}, 403: {"description": "Недостаточно прав"}},
)
async def update_user_role(
    user_id: int,
    payload: schemas.UserRoleUpdate,
    db: AsyncSession = Depends(get_db),
    admin: models.User = Depends(require_roles("admin")),
) -> models.User:
    user = await db.get(models.User, user_id)
    if user is None:
        raise NotFoundError("Пользователь", user_id)
    user.role = payload.role
    await db.commit()
    return user
