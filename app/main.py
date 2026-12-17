"""Точка входа: создание приложения, middleware, обработчики ошибок и подключение маршрутов."""
import inspect
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app import docs_page
from app.bootstrap import init_database
from app.config import settings
from app.exceptions import register_exception_handlers
from app.logging_config import setup_logging
from app.routers import (
    auth,
    equipment,
    laboratories,
    maintenance,
    notifications,
    requests,
    reservations,
    statistics,
    system,
    users,
)

setup_logging(settings.log_level)
logger = logging.getLogger("app.http")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await init_database()
    yield


app = FastAPI(
    title="Smart University — Система бронирования оборудования",
    description=inspect.cleandoc("""
    ### 🎓 Бронирование лабораторного оборудования

    **Для обычных пользователей** есть простой веб-интерфейс на главной странице (`/`).
    Эта страница нужна разработчикам: здесь описаны все запросы API.

    **Как пользоваться API:**
    1. Зарегистрируйтесь в разделе **`1. Пользователи`** и войдите через **`0. Авторизация`** (кнопка **Authorize**).
    2. Администратор создаёт лаборатории и оборудование (разделы `2` и `3`).
    3. Пользователь бронирует оборудование в разделе **`4. Бронирование`**; пересечение по времени даёт `409`.
    4. Бронь согласуют **администратор (шаг 1)** и **проректор (шаг 2)**, пользователь получает уведомления (раздел `5`).
    5. Заявки на установку ПО, новое оборудование и др. подаются в разделе **`8. Обращения`**.

    Ошибки возвращаются в едином формате: `{"error": {"code": "...", "message": "...", "details": {...}}}`.

    ---
    * 📖 [Документация ReDoc](/redoc)
    * 📊 [OpenAPI (JSON)](/openapi.json)
    """),
    version="2.1.0",
    docs_url=None,  # стандартный Swagger UI заменён оформленной страницей docs_page
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "X-Request-ID"],
)

register_exception_handlers(app)


@app.middleware("http")
async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Идентификатор запроса, журнал запросов и базовые заголовки безопасности."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    logger.info("%s %s -> %s (%.1f ms) rid=%s", request.method, request.url.path, response.status_code, elapsed_ms, request_id)
    return response


app.include_router(system.router)
app.include_router(docs_page.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(laboratories.router)
app.include_router(equipment.router)
app.include_router(equipment.statuses_router)
app.include_router(maintenance.router)
app.include_router(reservations.router)
app.include_router(requests.router)
app.include_router(notifications.router)
app.include_router(statistics.router)
