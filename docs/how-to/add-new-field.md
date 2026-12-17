# Как добавить новое обязательное поле (например, `inventory_number` у оборудования)

1. Модель: добавить столбец в `app/models.py` (`Mapped[str] = mapped_column(String(50))`).
2. Миграция: `alembic revision -m "add inventory number"`; в `upgrade()` добавить столбец (для существующих строк указать `server_default`), в `downgrade()` удалить.
3. Схемы: поле в `EquipmentCreate` (обязательное), `EquipmentUpdate` (необязательное), `EquipmentResponse`.
4. Маршрут: при необходимости проверить уникальность в `_validate_links` (`routers/equipment.py`).
5. Интерфейс: поле в форме «Новое оборудование» (`viewManage` в `app/static/index.html`).
6. Тесты и документация: обновить фикстуру `equipment_id`, добавить тест, обновить `docs/architecture/data-model.md` и `CHANGELOG.md`.
7. Применить: `alembic upgrade head`, `pytest`.
