# Runbook: эксплуатация
| Ситуация | Диагностика | Действие |
|---|---|---|
| API не отвечает | `docker compose ps`, `curl localhost:8000/health` | `docker compose logs web`; `docker compose restart web` |
| `/health` отдаёт 503 | Контейнер `db` не готов | `docker compose logs db`; дождаться healthy; проверить `DATABASE_URL` |
| Ошибка миграции при старте | `docker compose logs web` | Проверить `alembic current`; при расхождении схемы: бэкап и `alembic upgrade head` |
| Пользователь жалуется на ошибку | В ответе есть `X-Request-ID` | Найти строку в логе: `docker compose logs web \| grep <id>` |
| Забыт пароль администратора | - | Задать новый `ADMIN_EMAIL` и `ADMIN_PASSWORD`, перезапустить (создаётся, если email новый) или сменить хеш в БД |
| Нужно откатить версию | `alembic history` | `alembic downgrade -1`, вернуть предыдущий образ |
Резервная копия: `docker compose exec db pg_dump -U smart smart_university > backup.sql`. Восстановление: `psql -U smart smart_university < backup.sql`.
Мониторинг: `/health`, логи (`LOG_LEVEL`), `docker stats`.
