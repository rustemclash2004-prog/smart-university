# Настройки (переменные окружения)

| Переменная | По умолчанию | Описание |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///./test.db` | Строка подключения; для PostgreSQL `postgresql+asyncpg://user:pass@host:5432/db` |
| `SECRET_KEY` | тестовое значение | Ключ подписи JWT. **В эксплуатации задать длинную случайную строку** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Срок жизни токена |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | не заданы | Первый администратор создаётся при старте, если задано обе |
| `REQUIRE_AUTH_FOR_RESERVATIONS` | `false` | `true`: токен обязателен для бронирования и чтения броней/уведомлений |
| `CAMPUS_UTC_OFFSET_HOURS` | `5` | Часовой пояс вуза (Актобе = 5); по нему считаются рабочие часы 08:00-20:00 |
| `REQUIRE_VICE_RECTOR_APPROVAL` | `true` | `true`: брони и закупки проходят два шага (администратор, затем проректор); `false`: достаточно администратора |
| `DEMO_MODE` | `false` | Кнопки быстрого входа на странице входа (только для демонстрации) |
| `LOG_LEVEL` | `INFO` | Уровень журнала |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `smart` / `smart_password` / `smart_university` | Параметры контейнера БД в Compose |

Секреты хранятся в `.env` (в репозиторий не попадает) или в хранилище секретов CI/CD; в Docker-образ они не копируются.
