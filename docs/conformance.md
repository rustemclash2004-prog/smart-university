# Соответствие проекта методическим материалам курса

Источник: УМКД (15 практических и 15 лабораторных работ). Проект относится к теме **LabReserve** («Зертханалық жабдықты брондау»:
лабораторная №6, задание 2; лабораторная №7, задание 2; итоговый проект, вариант 3). Числовые минимумы взяты из таблиц
«обязательные результаты» лабораторных; сверьте их с вашей версией методички.

**Обозначения:** ✅ реализовано в проекте · 📝 документ подготовлен (проверьте и дополните своими данными) · ⚠️ нужно выполнить вручную · ❌ не реализовано.

> Код написан и проверен статически (компиляция, поиск неиспользуемых импортов) и частично в браузере (веб-интерфейс на макете API).
> **Полный прогон `pytest`, `docker compose up` и Newman нужно выполнить у себя** — см. раздел «Как проверить» в конце.

## Требования предметной области LabReserve

| Требование | Статус | Где |
|---|:---:|---|
| Ресурсы `laboratories`, `equipment`, `users`, `reservations` | ✅ | `app/routers/` |
| Таблицы `maintenance`, `equipment_statuses` (лаб. №7) | ✅ | `app/models.py`, миграции 0001-0002 |
| Один прибор не может быть у двух пользователей на пересекающийся интервал | ✅ | `services/reservations.py`, EXCLUDE в миграции 0003 |
| Код 409 Conflict при конфликте | ✅ | `ConflictError` |
| Поиск свободного оборудования по времени | ✅ | `GET /equipment/available` |
| Отмена брони | ✅ | `DELETE /reservations/{id}` |
| Изменение (перенос) брони | ✅ | `PATCH /reservations/{id}` |
| Хранение технического состояния оборудования | ✅ | `equipment_statuses`, `PATCH /equipment/{id}` |
| Роли пользователей (студент, преподаватель, администратор, проректор) | ✅ | `app/auth.py` |
| Двуязычный интерфейс (русский, казахский) с переключателем | ✅ | `app/static/index.html`, `app/static/i18n/kk.json`, ADR-0006 |
| Двухшаговое согласование брони (администратор → проректор) | ✅ | `services/workflow.py`, `approval_flow.py`, ADR-0005 |
| Обращения: установка ПО, новое оборудование и др. | ✅ | `routers/requests.py`, `services/service_requests.py` |
| Статистика использования | ✅ | `GET /statistics/equipment-usage` |
| Транзакционная проверка + тест конкурентного бронирования | ✅ | `tests/test_concurrency_and_e2e.py` |

## Практические работы

| № | Тема | Что требуется от проекта | Статус | Где |
|---|---|---|:---:|---|
| 1 | Модели жизненного цикла, риски | Обоснование модели, реестр рисков | 📝 | [lifecycle-agile](./explanation/lifecycle-agile.md), [risks](./explanation/risks.md) |
| 2 | Agile, Scrum/Kanban | Backlog, DoR/DoD, спринты | 📝 | [lifecycle-agile](./explanation/lifecycle-agile.md) |
| 3 | Требования | FR/NFR, User Stories, Use Case, трассировка | 📝 | [requirements](./reference/requirements.md) |
| 4 | Архитектура и проектирование | SOLID, паттерны, C4, ADR | 📝 ✅ | [c4](./architecture/c4.md), [adr](./adr/) |
| 5 | Python / основы | Типизация, исключения, модули | ✅ | `app/exceptions.py`, `app/services/` |
| 6 | FastAPI + PostgreSQL | CRUD ≥5 маршрутов, Create/Update/Response, ORM, миграции, коды 200/201/204/400/401/403/404/409/422/500, ≥8 тестов | ✅ | `app/`, `tests/`, `migrations/` |
| 7 | Проектирование БД | ER (1:1, 1:N, M:N), словарь данных, нормализация, DDL, транзакции, индексы, миграции up/down | ✅ 📝 | [data-model](./architecture/data-model.md), [sql](./sql/) |
| 8 | Тестирование | Уровни тестов, TC, покрытие (line+branch), дефекты | ✅ 📝 | [testing](./reference/testing.md), [defects](./explanation/defects.md) |
| 9 | Тестирование API (Postman) | Коллекция, окружения, JSON Schema, data-driven, Newman | ✅ ⚠️ | `postman/`, отчёт Newman нужно запустить |
| 10 | Качество кода | ≥2 статических инструмента, долг, quality gate | ✅ 📝 | [quality](./reference/quality.md), [tech-debt](./explanation/tech-debt.md) |
| 11 | Docker | Многостадийный образ, non-root, healthcheck, volume, сеть, лимиты | ✅ ⚠️ | `Dockerfile`, `compose.yaml` |
| 12 | CI/CD | Lint, тесты, покрытие, артефакт, скан безопасности, матрица, staging | ✅ ⚠️ | `.github/workflows/ci.yml` |
| 13 | Безопасность | Модель угроз, матрица доступа, BOLA, инъекции | ✅ 📝 | [security](./reference/security.md), `tests/test_security_api.py` |
| 14 | Документация | Структура docs/, README, CHANGELOG, ADR, RUNBOOK, mkdocs | ✅ 📝 | эта папка |
| 15 | Итоговый проект и защита | ≥12 FR, ≥6 NFR, ≥10 US, C4, ≥2 ADR, JWT, логирование, health, Compose, демо | ✅ 📝 ⚠️ | всё выше; презентацию и демо нужно подготовить |

## Итоговые минимумы (лабораторные №6-№8, №15)

| Минимум | Требуется | В проекте | Статус |
|---|---|---|:---:|
| Связанные таблицы | ≥5 | 11 (users, user_profiles, laboratories, laboratory_managers, equipment_statuses, equipment, maintenance, reservations, notifications, service_requests, approvals) | ✅ |
| Связи | 1:1, 1:N, M:N | user_profiles (1:1), laboratories→equipment (1:N), laboratory_managers (M:N) | ✅ |
| Endpoint-ы | ≥12 | 46 | ✅ |
| Методы | GET, POST, PUT/PATCH, DELETE | все | ✅ |
| Схемы Pydantic | Create, Update, Response | для каждого ресурса | ✅ |
| Валидация | ≥5 правил | email, длина пароля, роль, статусы, интервалы, рабочие часы, лимиты, уникальность | ✅ |
| Обработка ошибок | ≥3 случая | AppError-иерархия + 5 обработчиков | ✅ |
| Бизнес-правила | ≥8 | 16 ([data-model](./architecture/data-model.md)) | 📝 |
| Ограничения целостности | ≥8 | 15+ (CHECK, UNIQUE, FK, составной PK) | ✅ |
| Демо-данные | ≥50 записей | ≈75 (`python -m app.seed`) | ✅ |
| SQL-запросы | ≥10 SELECT, ≥5 JOIN, ≥3 агрегата, транзакция | [docs/sql](./sql/) | 📝 |
| Индексы | ≥2 | 8, включая составной для поиска пересечений | ✅ |
| Миграции | ≥2 версии, up/down | 4 версии, тест `test_migrations.py` | ✅ |
| Тесты | Unit ≥10, integration ≥6, API ≥8, auth ≥4, negative ≥5, regression ≥3, boundary ≥5, e2e ≥2, acceptance ≥3 | 31 / 131 / 108 / 40 / 56 / 6 / 9 / 5 / 8 | ✅ |
| Покрытие | ≥70% | порог 80% в CI, значение покажет `pytest --cov` | ⚠️ |
| JWT-аутентификация + роли | да | да, плюс защита владельца | ✅ |
| Логирование, health-check | да | `app/main.py`, `GET /health` | ✅ |
| Docker Compose | да | `compose.yaml` | ✅ |
| C4 Context + Container, ≥2 ADR | да | [c4](./architecture/c4.md), 6 ADR | 📝 |
| Postman: ≥2 окружения, JSON Schema, data-driven | да | 2 окружения, 2 схемы, data-файл | ✅ |
| Mock/stub | ≥1 | заглушки каналов уведомлений в unit-тестах; Postman Mock Server требует аккаунта Postman | ⚠️ |
| Скан зависимостей и образа | да | pip-audit, bandit, Trivy в CI | ✅ |
| Defect reports | ≥3 | 6 реальных дефектов из истории проекта | 📝 |
| Реестры | риски ≥7-8, технический долг ≥7 | 9 рисков, 8 пунктов долга | 📝 |

## Что осталось сделать вручную

1. Прогнать проверки и **сохранить скриншоты** (pytest, покрытие, Newman, Swagger, веб-интерфейс, зелёный CI).
2. Создать репозиторий GitHub, запушить проект, оформить хотя бы один Pull Request с комментариями ревью (лаб. №10, №12).
3. Измерить размер образа (`docker images`) и записать результат скана Trivy (лаб. №11).
4. Подготовить отчёты по каждой работе по шаблонам методички и презентацию для защиты; отрепетировать демо по [сценарию](./how-to/demo-script.md).
5. При желании включить Postman Mock Server и добавить папку «06 Mock Scenarios».

## Как проверить

```bash
pip install -r requirements-dev.txt
pytest -v --cov                                  # все тесты и покрытие
ruff check . ; mypy app ; bandit -r app -c pyproject.toml -ll
docker compose up --build                        # затем http://localhost:8000/
newman run postman/Smart_University.postman_collection.json -e postman/Docker.postman_environment.json
mkdocs serve                                     # сайт документации
```
