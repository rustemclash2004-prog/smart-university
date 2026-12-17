# Модель данных

## ER-диаграмма
```mermaid
erDiagram
    users ||--o| user_profiles : "1:1 профиль"
    users ||--o{ reservations : "создаёт"
    users ||--o{ notifications : "получает"
    users ||--o{ service_requests : "подаёт"
    users ||--o{ approvals : "принимает решения"
    equipment ||--o{ service_requests : "связано с"
    users }o--o{ laboratories : "M:N laboratory_managers"
    laboratories ||--o{ equipment : "содержит"
    equipment_statuses ||--o{ equipment : "состояние"
    equipment ||--o{ reservations : "бронируется"
    equipment ||--o{ maintenance : "обслуживается"
    users {
        int id PK
        string email UK
        string password_hash
        string role "student|teacher|admin|vice_rector"
        datetime created_at
    }
    user_profiles {
        int id PK
        int user_id FK_UK
        string full_name
        string department
        string phone
    }
    laboratories {
        int id PK
        string name
        string room_number "UK вместе с name"
        text description
    }
    laboratory_managers {
        int laboratory_id PK_FK
        int user_id PK_FK
    }
    equipment_statuses {
        int id PK
        string code UK
        string name
        bool is_bookable
    }
    equipment {
        int id PK
        string name
        text description
        string serial_number UK
        int lab_id FK
        int status_id FK
    }
    maintenance {
        int id PK
        int equipment_id FK
        datetime start_time
        datetime end_time
        text description
        int created_by FK
    }
    reservations {
        int id PK
        int user_id FK
        int equipment_id FK
        datetime start_time
        datetime end_time
        string purpose
        string status "pending|admin_approved|approved|rejected|cancelled"
        datetime created_at
    }
    notifications {
        int id PK
        int user_id FK
        text message
        datetime created_at
    }
    service_requests {
        int id PK
        int user_id FK
        string request_type "software_install|new_equipment|repair|access|other"
        string title
        text description
        string priority "low|normal|high|urgent"
        int equipment_id FK
        int lab_id FK
        int estimated_cost
        string status "pending|admin_approved|approved|in_progress|done|rejected|cancelled"
        text resolution
    }
    approvals {
        int id PK
        string subject_type "reservation|request"
        int subject_id
        int step
        string role
        string action "approved|rejected|reset"
        int decided_by FK
        text comment
        datetime created_at
    }
```

## Словарь данных
| Таблица | Назначение | Ключевые поля и правила |
|---|---|---|
| users | Учётные записи | `email` уникален; `role` ∈ {student, teacher, admin, vice_rector}; пароль только как bcrypt-хеш |
| user_profiles | Профиль (1:1) | `user_id` уникален; ФИО, кафедра, телефон |
| laboratories | Лаборатории | пара (`name`, `room_number`) уникальна |
| laboratory_managers | Ответственные (M:N) | составной первичный ключ (laboratory_id, user_id) |
| equipment_statuses | Справочник состояний | `code` уникален; `is_bookable` определяет, можно ли бронировать |
| equipment | Оборудование | `serial_number` уникален; `lab_id`, `status_id` необязательны (NULL = доступно) |
| maintenance | Плановое обслуживание | `end_time > start_time`; блокирует бронирование |
| reservations | Брони | `end_time > start_time`; `status` ∈ {pending, admin_approved, approved, rejected, cancelled}; активные: pending, admin_approved, approved |
| notifications | Уведомления | принадлежат пользователю |
| service_requests | Обращения (ПО, закупки, ремонт, доступ) | `request_type`, `priority`, `status` ограничены CHECK; необязательные связи с оборудованием и лабораторией |
| approvals | Журнал решений по шагам согласования | `subject_type` + `subject_id` указывают на бронь или обращение; `action` ∈ {approved, rejected, reset}; запись только добавляется |

## Бизнес-правила
1. Email уникален; администратор не создаётся регистрацией.
2. Начало брони раньше окончания.
3. Нельзя бронировать в прошлом.
4. Бронь целиком в рабочих часах (08:00-20:00 по времени вуза) в пределах одного дня.
5. Активные брони (pending, approved) одного прибора не пересекаются; встык допускается.
6. Бронь не пересекается с обслуживанием, а обслуживание не планируется поверх активных броней.
7. Прибор в состоянии с `is_bookable = false` не бронируется.
8. Отклонённые и отменённые брони время не занимают, но остаются в истории.
9. Решение по заявке принимается один раз (только из `pending`).
10. Перенос одобренной брони возвращает её в `pending`.
11. Лабораторию с оборудованием и оборудование с бронями удалить нельзя.
12. Пользователь управляет только своими бронями; администратор любыми.
13. Бронь согласуют по шагам: администратор, затем проректор; каждый шаг доступен только своей роли.
14. Бронь в статусе `admin_approved` время уже занимает; перенос согласованной брони начинает согласование заново.
15. У каждого типа обращения свой путь согласования; закупка оборудования требует администратора и проректора.
16. Выполнение обращения (`in_progress`, `done`) доступно только администратору и только после одобрения.

## Ограничения целостности
CHECK: роль пользователя, статус брони, период брони, период обслуживания, тип, приоритет и статус обращения, предмет и действие в журнале решений. UNIQUE: email, (name, room_number), serial_number, code статуса, user_id профиля.
Составной PK у `laboratory_managers`. Внешние ключи между всеми связанными таблицами. В PostgreSQL дополнительно EXCLUDE-ограничение
`ex_reservations_no_overlap` (миграция 0003): `EXCLUDE USING gist (equipment_id WITH =, tsrange(start_time, end_time) WITH &&) WHERE (status IN ('pending','admin_approved','approved'))`.

## Индексы
`ix_users_email` (уникальный), `ix_laboratories_name`, `ix_equipment_name`, `ix_equipment_lab_id`, `ix_reservations_user_id`,
`ix_reservations_equipment_period` (equipment_id, start_time, end_time) для поиска пересечений, `ix_maintenance_equipment_id`, `ix_notifications_user_id`.

## Нормализация
**1НФ:** все поля атомарны, нет повторяющихся групп. **2НФ:** составной ключ только у `laboratory_managers`, неключевых полей там нет, частичных зависимостей нет.
**3НФ:** транзитивных зависимостей нет: состояние оборудования вынесено в `equipment_statuses`, профиль в `user_profiles`, ответственные в ассоциативную таблицу.
Осознанная денормализация отсутствует.

## Миграции Alembic
| Версия | Содержание |
|---|---|
| 0001 | users, user_profiles, laboratories, equipment_statuses (+ данные), equipment, reservations, notifications |
| 0002 | maintenance, laboratory_managers |
| 0003 | EXCLUDE-ограничение на пересечение броней (только PostgreSQL) |
| 0004 | Роль `vice_rector`, статус `admin_approved`, таблицы `service_requests` и `approvals`; EXCLUDE учитывает `admin_approved` |

Команды: `alembic upgrade head`, `alembic downgrade -1`, `alembic downgrade base`, `alembic history`.
