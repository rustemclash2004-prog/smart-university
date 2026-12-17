# 🎓 Smart University — LabReserve

Система бронирования лабораторного оборудования университета: веб-интерфейс для студентов и преподавателей,
REST API, защита от двойного бронирования, подтверждение заявок администратором, уведомления и статистика использования.

![Веб-интерфейс: бронирование](./docs/img/ui-booking.png)

## 1. Проблема и цель

Оборудование бронируется устно, в чатах и таблицах: два человека занимают один прибор, администратор не видит загрузку,
а студент не знает, когда прибор свободен. **Цель** — единая система, где видно свободное время, заявка создаётся за
минуту, а пересечение броней технически невозможно.

## 2. Возможности

- **Веб-интерфейс на русском и казахском языках** (главная страница `/`): каталог, шкала занятости дня, выбор времени одним нажатием,
  «Мои брони» (перенос и отмена), уведомления; для администратора: заявки, управление, статистика.
- **Поиск свободного оборудования** на нужное время и расписание занятости конкретного прибора.
- **Бронирование** с проверкой пересечений, рабочих часов и технического состояния; перенос и отмена брони.
- **Обслуживание оборудования**: на время ТО прибор нельзя забронировать.
- **Два языка интерфейса**: русский и казахский, переключатель «РУС / ҚАЗ» в шапке, выбор запоминается.
- **Двухшаговое согласование**: бронь подтверждают администратор, затем проректор; журнал решений, причины отказов, уведомления каждому участнику.
- **Обращения**: заявки на установку ПО, покупку оборудования, ремонт, доступ; свой путь согласования для каждого типа, исполнение с итогом.
- **Роли** (студент, преподаватель, администратор, проректор), JWT, защита чужих данных (BOLA/IDOR).
- **Уведомления** (каналы по паттерну Strategy), **статистика использования**, health-check, единый формат ошибок.
- Миграции **Alembic**, **PostgreSQL**, Docker Compose, CI/CD (GitHub Actions).

## 3. Технологии

Python 3.11+ · FastAPI · SQLAlchemy 2 (async) · PostgreSQL 16 · Alembic · JWT (PyJWT) + bcrypt · pytest ·
Docker / Docker Compose · GitHub Actions · Postman/Newman · ruff · mypy · bandit.

## 4. Быстрый старт (Docker)

```bash
git clone <URL-репозитория> && cd smart_university
cp .env.example .env            # необязательно: поменяйте пароли и SECRET_KEY
docker compose up --build       # применяются миграции, поднимаются PostgreSQL и API
docker compose exec web python -m app.seed   # демо-данные (по желанию)
```

| Что | Адрес |
|---|---|
| Веб-интерфейс | http://localhost:8000/ |
| Документация API (Swagger) | http://localhost:8000/docs |
| Health-check | http://localhost:8000/health |

Демо-аккаунты после `app.seed` (на странице входа есть кнопки быстрого входа при `DEMO_MODE=true`):
`admin@university.edu` / `admin12345`, `prorector@university.edu` / `prorector12345`, `teacher@university.edu` / `teacher12345`, `student@university.edu` / `student12345`.

Остановка: `docker compose down` (данные сохраняются в volume), `docker compose down -v` — удалить и данные.

## 5. Запуск без Docker

```powershell
py -3.12 -m venv .venv ; .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:ADMIN_EMAIL="admin@university.edu"; $env:ADMIN_PASSWORD="admin12345"; $env:DEMO_MODE="true"
python -m app.seed
python -m uvicorn app.main:app --reload
```

По умолчанию используется SQLite (`test.db`); для PostgreSQL задайте `DATABASE_URL` и выполните `alembic upgrade head`.

## 6. Настройки

Все параметры задаются переменными окружения (см. [.env.example](./.env.example) и [docs/reference/configuration.md](./docs/reference/configuration.md)).
Главные: `DATABASE_URL`, `SECRET_KEY`, `ADMIN_EMAIL`/`ADMIN_PASSWORD`, `CAMPUS_UTC_OFFSET_HOURS` (по умолчанию 5, Актобе),
`REQUIRE_AUTH_FOR_RESERVATIONS`, `REQUIRE_VICE_RECTOR_APPROVAL`, `DEMO_MODE`.

## 7. Роли и доступ

| Действие | Студент / Преподаватель | Администратор | Проректор |
|---|:---:|:---:|:---:|
| Каталог, свободное время | ✅ (без токена) | ✅ | ✅ |
| Бронь, перенос, отмена **своих** броней | ✅ | ✅ (любых) | только свои |
| Просмотр броней | свои | все | все |
| Подать обращение (ПО, оборудование, ремонт) | ✅ | ✅ | ✅ |
| **Шаг 1** согласования броней и обращений | ❌ | ✅ | ❌ |
| **Шаг 2** согласования (подтверждение проректором) | ❌ | ❌ | ✅ |
| Исполнение обращений («в работе», «выполнено») | ❌ | ✅ | ❌ |
| Лаборатории, оборудование, обслуживание, роли, статистика | ❌ | ✅ | ❌ |

**Как проходит бронь:** `pending` → администратор согласовал → `admin_approved` → проректор подтвердил → `approved`. Отказ возможен на любом шаге, с причиной.
Закупка оборудования идёт тем же путём (администратор, затем проректор), установка ПО, ремонт и доступ — через администратора. Второй шаг отключается настройкой `REQUIRE_VICE_RECTOR_APPROVAL=false`.
Проректора назначает администратор (`PATCH /users/{id}/role`), при регистрации эта роль недоступна ([ADR-0005](./docs/adr/0005-two-step-approval-and-service-requests.md)).

Режим `REQUIRE_AUTH_FOR_RESERVATIONS=false` (по умолчанию) допускает бронирование **без токена** по `user_id`;
если токен передан, он всегда применяется и чужие данные защищены. Для реальной эксплуатации включите `true`
(подробнее: [ADR-0003](./docs/adr/0003-authentication-and-optional-anonymous-mode.md)).

## 8. API

Ресурсы: `/api/v1/{auth, users, laboratories, equipment, equipment-statuses, reservations, requests, notifications, maintenance, statistics}`.
Полный перечень — [docs/reference/api.md](./docs/reference/api.md) и Swagger на `/docs`. Ошибки единого формата:

```json
{"error": {"code": "CONFLICT", "message": "Это время уже занято другой бронью", "details": {"conflict_with": "reservation", "conflict_id": 7}}}
```

## 9. Тесты и качество

```bash
pytest -v                     # 165 тестовых функций (unit, integration, e2e, concurrency, migrations, i18n)
pytest --cov                  # покрытие с ветвлениями, порог 80%
ruff check . && mypy app && bandit -r app -c pyproject.toml -ll
newman run postman/Smart_University.postman_collection.json -e postman/Docker.postman_environment.json
```

Подробнее: [docs/reference/testing.md](./docs/reference/testing.md), [docs/reference/quality.md](./docs/reference/quality.md).

## 10. CI/CD

GitHub Actions: ruff, mypy (информативно), bandit, pip-audit → тесты на Python 3.11 и 3.12 с покрытием и артефактами →
сборка Docker-образа, скан Trivy, запуск стека, smoke-тест и Newman → публикация staging-образа в GHCR (ветка `main`).

## 11. Документация

Индекс: [docs/index.md](./docs/index.md). **Соответствие методическим материалам курса: [docs/conformance.md](./docs/conformance.md).**
Дополнительно: [CHANGELOG](./CHANGELOG.md) · [CONTRIBUTING](./CONTRIBUTING.md) · [SECURITY](./SECURITY.md) · [RUNBOOK](./RUNBOOK.md).

## 12. Структура проекта

```
app/            main.py (приложение), routers/, services/, models.py, schemas.py, auth.py, exceptions.py, static/index.html (веб-интерфейс)
migrations/     Alembic: 0001 схема, 0002 обслуживание и ответственные (M:N), 0003 защита от пересечений (PostgreSQL), 0004 проректор, обращения, журнал решений
tests/          unit, integration, security, concurrency, e2e, migrations
postman/        коллекция (папки 01-07), окружения, data-файл
docs/           требования, архитектура (C4, ER, UML), ADR, SQL, процессы, соответствие курсу
```

## 13. Ограничения и развитие

Открытый режим бронирования без токена (осознанное допущение, отключается настройкой), нет e-mail/Telegram-доставки
(есть заглушка канала), нет повторяющихся броней и rate limiting. См. [docs/explanation/tech-debt.md](./docs/explanation/tech-debt.md).

Лицензия: [MIT](./LICENSE).
