# Запуск через Docker

1. Установите Docker Desktop и запустите его.
2. `cp .env.example .env` (необязательно) и поменяйте пароли.
3. `docker compose up --build` — собирается образ, поднимается PostgreSQL, применяются миграции (`alembic upgrade head`), стартует API.
4. Откройте http://localhost:8000/ (интерфейс), `/docs` (API), `/health`.
5. Демо-данные: `docker compose exec web python -m app.seed`.
6. Логи: `docker compose logs -f web`. Остановка: `docker compose down` (`-v` удалит данные).

Проверка устойчивости: `docker compose restart web` — данные сохраняются (volume `postgres_data`). Размер образа: `docker images smart-university-api`.
Скан образа: `trivy image smart-university-api:2.0.0`.
