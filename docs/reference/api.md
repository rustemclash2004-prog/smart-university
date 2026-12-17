# Справочник API

Интерактивная документация: `/docs` (Swagger), `/redoc`, схема `/openapi.json`. Базовый префикс: `/api/v1`.

## Эндпоинты
| Метод | Путь | Описание | Доступ |
|---|---|---|---|
| POST | `/auth/login` | Вход (form: `username`=email, `password`), выдаёт JWT | все |
| POST | `/users` | Регистрация (student/teacher) | все |
| GET | `/users/me` | Текущий пользователь | токен |
| GET/PUT | `/users/me/profile` | Профиль (связь 1:1) | токен |
| GET | `/users` | Список пользователей | admin |
| PATCH | `/users/{id}/role` | Смена роли | admin |
| GET | `/laboratories`, `/laboratories/{id}` | Лаборатории (поиск `q`, пагинация) | все |
| POST/PATCH/DELETE | `/laboratories[/{id}]` | Управление лабораториями | admin |
| GET | `/laboratories/{id}/managers` | Ответственные | токен |
| PUT/DELETE | `/laboratories/{id}/managers/{user_id}` | Назначить / снять ответственного | admin |
| GET | `/equipment`, `/equipment/{id}` | Каталог (фильтры `lab_id`, `status_id`, `q`) | все |
| GET | `/equipment/available?start&end[&lab_id]` | Свободное оборудование на интервал | все |
| GET | `/equipment/{id}/availability?date=` | Занятое и свободное время на дату | все |
| POST/PATCH/DELETE | `/equipment[/{id}]` | Управление оборудованием | admin |
| GET | `/equipment-statuses` | Справочник состояний | все |
| GET/POST | `/equipment/{id}/maintenance` | Обслуживание: список / запланировать | все / admin |
| DELETE | `/maintenance/{id}` | Отменить обслуживание | admin |
| POST | `/reservations` | Создать бронь | токен или `user_id` |
| GET | `/reservations`, `/reservations/{id}` | История и фильтры (`user_id`, `status`, `equipment_id`, `date_from`, `date_to`, `awaiting_me`); администратор и проректор видят все | токен или открытый режим |
| PATCH | `/reservations/{id}` | Перенести бронь | владелец / admin |
| DELETE | `/reservations/{id}` | Отменить бронь (статус `cancelled`) | владелец / admin |
| PATCH | `/reservations/{id}/status` | Решение на своём шаге: администратор (шаг 1), проректор (шаг 2); `comment` — причина | admin, vice_rector |
| GET | `/reservations/{id}/approvals` | Журнал решений по брони | владелец, admin, vice_rector |
| GET | `/requests/types` | Типы обращений и путь согласования | все |
| POST | `/requests` | Подать обращение (ПО, оборудование, ремонт, доступ, другое) | токен |
| GET | `/requests`, `/requests/{id}` | Свои обращения; администратор и проректор видят все (`status`, `request_type`, `user_id`, `awaiting_me`) | токен |
| GET | `/requests/{id}/approvals` | Журнал решений по обращению | владелец, admin, vice_rector |
| PATCH | `/requests/{id}/decision` | Решение на своём шаге (как у броней) | admin, vice_rector |
| PATCH | `/requests/{id}/progress` | `in_progress` или `done` + `resolution` (после одобрения) | admin |
| DELETE | `/requests/{id}` | Отменить обращение, пока оно на согласовании | автор, admin |
| GET | `/notifications` | Уведомления (`user_id`) | токен или открытый режим |
| POST | `/notifications` | Отправить уведомление | admin |
| GET | `/statistics/equipment-usage?date_from&date_to` | Статистика использования | admin |
| GET | `/health` | Проверка сервера и БД (вне префикса) | все |
| GET | `/i18n/kk.json` | Словарь казахского перевода интерфейса (вне префикса) | все |
| GET | `/config/public` | Публичные настройки для интерфейса | все |

## Коды ответов
| Код | Когда |
|---|---|
| 200 / 201 / 204 | Успех / создано / успех без тела (удаление, отмена) |
| 400 | Нарушено бизнес-правило: время в прошлом, вне рабочих часов, начало позже конца |
| 401 | Нет или неверный токен, неверный пароль |
| 403 | Недостаточно прав или чужой ресурс |
| 404 | Ресурс не найден |
| 409 | Конфликт: время занято, дубликат, повторное решение, удаление связанных данных |
| 422 | Ошибка валидации входных данных |
| 500 | Внутренняя ошибка (детали не раскрываются) |
| 503 | `/health`: база данных недоступна |

## Формат ошибки
```json
{"error": {"code": "CONFLICT", "message": "Это время уже занято другой бронью",
           "details": {"conflict_with": "reservation", "conflict_id": 7}}}
```
Коды: `UNAUTHORIZED, FORBIDDEN, RESOURCE_NOT_FOUND, NOT_FOUND, CONFLICT, INTEGRITY_ERROR, BUSINESS_RULE_VIOLATION, VALIDATION_ERROR, METHOD_NOT_ALLOWED, INTERNAL_ERROR`.
Каждый ответ содержит `X-Request-ID` (его можно передать в запросе); списки возвращают `X-Total-Count`.

## Примеры
```http
POST /api/v1/reservations
Authorization: Bearer <token>
{"equipment_id": 1, "start_time": "2030-01-10T05:00:00Z", "end_time": "2030-01-10T07:00:00Z", "purpose": "Лабораторная №3"}
→ 201 {"id": 12, "user_id": 3, "equipment_id": 1, "status": "pending", ...}
```
Время передаётся в UTC (с `Z` или без); при `CAMPUS_UTC_OFFSET_HOURS=5` пример выше означает 10:00-12:00 по времени вуза.

## Согласование
Статусы брони: `pending` (ждёт администратора) → `admin_approved` (ждёт проректора) → `approved`; `rejected` и `cancelled` завершают заявку.
```http
PATCH /api/v1/reservations/12/status
Authorization: Bearer <токен администратора>
{"status": "approved", "comment": "Прибор свободен"}
→ 200 {"status": "admin_approved", "awaiting_role": "vice_rector", "approvals": [{"step": 1, "role": "admin", ...}]}
```
Проректор подтверждает тем же запросом (с его токеном); раньше администратора, за администратора или повторно решить нельзя: `403` (не ваша роль) либо `409` (уже обработана).
Статусы обращений: `pending`, `admin_approved`, `approved`, `in_progress`, `done`, `rejected`, `cancelled`.
