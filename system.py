from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.exceptions import NotFoundError
from app.services import WORK_END, WORK_START

router = APIRouter()

INDEX_FILE = Path(__file__).resolve().parent.parent / "static" / "index.html"
I18N_DIR = Path(__file__).resolve().parent.parent / "static" / "i18n"
SUPPORTED_LANGUAGES = ("kk",)  # русский — язык исходных текстов, словарь нужен только для остальных языков


@router.get("/", include_in_schema=False)
async def web_interface() -> FileResponse:
    """Веб-интерфейс для обычных пользователей."""
    return FileResponse(INDEX_FILE, media_type="text/html")


@router.get("/i18n/{lang}.json", include_in_schema=False)
async def i18n_dictionary(lang: str) -> FileResponse:
    """Словарь перевода интерфейса (ключ — русский текст, значение — перевод)."""
    if lang not in SUPPORTED_LANGUAGES:
        raise NotFoundError("Перевод", lang)
    return FileResponse(I18N_DIR / f"{lang}.json", media_type="application/json", headers={"Cache-Control": "no-cache"})


@router.get("/health", tags=["Служебные"], summary="Проверка работоспособности (health-check)")
async def health(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Проверяет, что сервер работает и база данных отвечает."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "error", "database": "unavailable"})
    return JSONResponse(content={"status": "ok", "database": "ok", "message": "Smart University API работает!"})


@router.get("/api/v1/config/public", tags=["Служебные"], summary="Публичные настройки для интерфейса")
async def public_config() -> dict:
    return {
        "utc_offset_hours": settings.campus_utc_offset_hours,
        "work_start": WORK_START.strftime("%H:%M"),
        "work_end": WORK_END.strftime("%H:%M"),
        "demo_mode": settings.demo_mode,
        "require_auth": settings.require_auth_for_reservations,
        "require_vice_rector_approval": settings.require_vice_rector_approval,
    }
