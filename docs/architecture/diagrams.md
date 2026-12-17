# UML-диаграммы

Диаграммы в формате Mermaid отображаются на GitHub и в `mkdocs`; PNG/SVG можно экспортировать на https://mermaid.live.

## Activity: процесс бронирования
```mermaid
flowchart TD
    A([Начало]) --> B["Пользователь выбирает прибор и день"]
    B --> C["Система показывает занятость и свободные времена"]
    C --> D["Пользователь выбирает длительность и время начала"]
    D --> E{"Интервал корректен: начало раньше конца, не в прошлом, рабочие часы?"}
    E -- Нет --> X1["Ошибка 400"]
    E -- Да --> F{"Пользователь и оборудование существуют, прибор доступен?"}
    F -- Нет --> X2["Ошибка 404 или 409"]
    F -- Да --> G{"Пересечение с активной бронью или обслуживанием?"}
    G -- Да --> X3["Ошибка 409: время занято"]
    G -- Нет --> H["Бронь создана: pending"]
    H --> I{"Решение администратора"}
    I -- Одобрить --> J["approved"]
    I -- Отклонить --> K["rejected, время свободно"]
    J --> L["Уведомление пользователю"]
    K --> L
    L --> M([Конец])
    X1 --> M
    X2 --> M
    X3 --> M
```

## Class: модель и основные классы
```mermaid
classDiagram
    class User { +int id +string email +string role }
    class UserProfile { +string full_name +string department }
    class Laboratory { +string name +string room_number }
    class EquipmentStatus { +string code +bool is_bookable }
    class Equipment { +string name +string serial_number }
    class Maintenance { +datetime start_time +datetime end_time }
    class Reservation { +datetime start_time +datetime end_time +string status }
    class Notification { +string message }
    class NotificationChannel { <<interface>> +send(db, user, message) }
    class DatabaseChannel
    class EmailLogChannel
    class NotificationDispatcher { +notify(db, user, message) }
    User "1" -- "0..1" UserProfile
    User "1" --> "*" Reservation
    User "1" --> "*" Notification
    User "*" -- "*" Laboratory : managers
    Laboratory "1" --> "*" Equipment
    EquipmentStatus "1" --> "*" Equipment
    Equipment "1" --> "*" Reservation
    Equipment "1" --> "*" Maintenance
    NotificationChannel <|.. DatabaseChannel
    NotificationChannel <|.. EmailLogChannel
    NotificationDispatcher o-- NotificationChannel
```

## Sequence: бронирование и подтверждение
```mermaid
sequenceDiagram
    actor S as Студент
    actor A as Администратор
    participant UI as Веб-интерфейс
    participant API as FastAPI
    participant DB as PostgreSQL
    S->>UI: Выбирает прибор, день и время
    UI->>API: GET /equipment/{id}/availability
    API-->>UI: занятые интервалы
    UI->>API: POST /reservations (JWT)
    API->>DB: блокировка прибора, проверка конфликтов, INSERT (pending)
    API-->>UI: 201 Created
    A->>UI: Открывает «Заявки»
    UI->>API: PATCH /reservations/{id}/status (JWT admin)
    API->>DB: UPDATE статуса, INSERT уведомления
    API-->>UI: 200 OK
    S->>UI: Открывает «Уведомления»
    UI->>API: GET /notifications
    API-->>UI: «Заявка одобрена»
```

## Component и Deployment
Диаграммы компонентов и контейнеров — в [c4.md](./c4.md). Развёртывание: ноутбук или сервер с Docker → Docker Compose (сеть `backend`) → контейнеры `web` и `db` + volume `postgres_data`; публикация staging-образа в GHCR из GitHub Actions.

## State: согласование брони (администратор, затем проректор)
```mermaid
stateDiagram-v2
    [*] --> pending : бронь создана
    pending --> admin_approved : администратор согласовал (шаг 1)
    pending --> rejected : администратор отклонил
    admin_approved --> approved : проректор подтвердил (шаг 2)
    admin_approved --> rejected : проректор отклонил
    pending --> cancelled : автор отменил
    admin_approved --> cancelled : автор отменил
    approved --> cancelled : автор отменил
    approved --> pending : перенос брони (согласование заново)
    admin_approved --> pending : перенос брони (согласование заново)
    approved --> [*]
    rejected --> [*]
    cancelled --> [*]
```

## State: обращение (путь зависит от типа)
```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> approved : администратор (установка ПО, ремонт, доступ)
    pending --> admin_approved : администратор (закупка оборудования)
    admin_approved --> approved : проректор
    pending --> rejected
    admin_approved --> rejected
    approved --> in_progress : администратор берёт в работу
    approved --> done
    in_progress --> done : выполнено, итог для заявителя
    pending --> cancelled : автор отменил
    admin_approved --> cancelled
```
