from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, schemas
from app.auth import create_access_token, verify_password
from app.database import get_db
from app.exceptions import UnauthorizedError

router = APIRouter(prefix="/api/v1/auth", tags=["0. Авторизация"])


@router.post(
    "/login",
    response_model=schemas.Token,
    summary="Вход в систему (получение JWT-токена)",
    description="Принимает email в поле `username` и пароль (form-data). Возвращает Bearer-токен.",
    responses={401: {"description": "Неверный email или пароль"}},
)
async def login(form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)) -> dict:
    email = form.username.strip().lower()
    user = (await db.execute(select(models.User).where(models.User.email == email))).scalars().first()
    if user is None or not verify_password(form.password, user.password_hash):
        raise UnauthorizedError("Неверный email или пароль")
    return {"access_token": create_access_token(user.id, user.role), "token_type": "bearer", "role": user.role}
