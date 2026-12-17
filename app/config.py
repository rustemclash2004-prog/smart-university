"""Настройки приложения: читаются из переменных окружения (и файла .env)."""
import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


def normalize_database_url(url: str) -> str:
    """Приводит стандартные URL PostgreSQL к асинхронному драйверу asyncpg."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix):]
    return url


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    database_url: str
    secret_key: str
    access_token_expire_minutes: int
    admin_email: Optional[str]
    admin_password: Optional[str]
    # False: бронирование возможно без токена (по user_id); True: токен обязателен
    require_auth_for_reservations: bool
    log_level: str
    # Часовой пояс вуза (смещение от UTC в часах): рабочие часы 08:00-20:00 считаются по нему
    campus_utc_offset_hours: int
    # Показывать на странице входа кнопки быстрого демо-входа (только для демонстрации)
    demo_mode: bool
    # True: бронь и часть обращений проходят два шага (администратор, затем проректор)
    require_vice_rector_approval: bool

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=normalize_database_url(os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./test.db")),
            secret_key=os.getenv("SECRET_KEY", "dev-secret-key-change-me-in-production-0000"),
            access_token_expire_minutes=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")),
            admin_email=os.getenv("ADMIN_EMAIL") or None,
            admin_password=os.getenv("ADMIN_PASSWORD") or None,
            require_auth_for_reservations=_env_bool("REQUIRE_AUTH_FOR_RESERVATIONS", False),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            campus_utc_offset_hours=int(os.getenv("CAMPUS_UTC_OFFSET_HOURS", "5")),
            demo_mode=_env_bool("DEMO_MODE", False),
            require_vice_rector_approval=_env_bool("REQUIRE_VICE_RECTOR_APPROVAL", True),
        )


settings = Settings.from_env()
