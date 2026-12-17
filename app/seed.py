"""Демонстрационные данные (идемпотентно, 90+ записей).

Запуск:  python -m app.seed                          (локально)
         docker compose exec web python -m app.seed  (в Docker)
"""
import asyncio
from datetime import datetime, timedelta

from sqlalchemy import insert, select

from app import models
from app.auth import hash_password
from app.bootstrap import init_database
from app.config import settings
from app.database import AsyncSessionLocal
from app.services import utcnow

USERS = [
    ("admin@university.edu", "admin12345", "admin", "Администратор системы"),
    ("prorector@university.edu", "prorector12345", "vice_rector", "Проректор по учебной работе"),
    ("teacher@university.edu", "teacher12345", "teacher", "Преподаватель физики"),
    ("student@university.edu", "student12345", "student", "Студент 3 курса"),
    ("student2@university.edu", "student12345", "student", None),
    ("student3@university.edu", "student12345", "student", None),
    ("teacher2@university.edu", "teacher12345", "teacher", None),
]

LABS = {
    ("Физическая лаборатория", "302"): ["Электронный микроскоп", "Осциллограф цифровой", "Лазерная установка", "Паяльная станция"],
    ("Химическая лаборатория", "215"): ["Спектрофотометр", "Центрифуга лабораторная", "Аналитические весы", "Вытяжной шкаф"],
    ("Лаборатория робототехники", "410"): ["3D-принтер", "Робот-манипулятор", "Дрон учебный", "Камера высокоскоростная"],
    ("Лаборатория информатики", "118"): ["Сервер для вычислений", "Стенд виртуализации"],
}


def campus_slot(day_offset: int, hour: int, minute: int = 0) -> datetime:
    """Момент времени (UTC) по времени вуза: сегодня + day_offset, hour:minute."""
    shift = timedelta(hours=settings.campus_utc_offset_hours)
    midnight = (utcnow() + shift).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + timedelta(days=day_offset, hours=hour, minutes=minute) - shift


async def seed() -> None:
    await init_database()
    async with AsyncSessionLocal() as session:
        if (await session.execute(select(models.Laboratory.id).limit(1))).first() is not None:
            print("Демо-данные уже добавлены.")
            return

        users = {}
        for email, password, role, full_name in USERS:
            user = (await session.execute(select(models.User).where(models.User.email == email))).scalars().first()
            if user is None:
                user = models.User(email=email, password_hash=hash_password(password), role=role)
                session.add(user)
                await session.flush()
                if full_name:
                    session.add(models.UserProfile(user_id=user.id, full_name=full_name, department="Факультет физики"))
            users[email] = user

        statuses = {s.code: s for s in (await session.execute(select(models.EquipmentStatus))).scalars().all()}
        equipment = []
        for (name, room), items in LABS.items():
            lab = models.Laboratory(name=name, room_number=room, description=f"Кабинет {room}")
            session.add(lab)
            await session.flush()
            await session.execute(
                insert(models.laboratory_managers).values(laboratory_id=lab.id, user_id=users["teacher@university.edu"].id)
            )
            for item in items:
                status = statuses["out_of_service"] if item == "Паяльная станция" else statuses["available"]
                eq = models.Equipment(name=item, lab_id=lab.id, status_id=status.id, description=f"{item} ({name})")
                session.add(eq)
                equipment.append(eq)
        await session.flush()

        bookable = [e for e in equipment if e.name != "Паяльная станция"]
        admin = users["admin@university.edu"]
        for eq in bookable[:3]:
            session.add(models.Maintenance(
                equipment_id=eq.id, start_time=campus_slot(6, 9), end_time=campus_slot(6, 12),
                description="Плановая калибровка", created_by=admin.id,
            ))

        requesters = [users[e] for e in ("student@university.edu", "student2@university.edu", "student3@university.edu", "teacher@university.edu")]
        statuses_cycle = ["approved", "admin_approved", "pending", "approved", "rejected", "admin_approved", "cancelled", "approved"]
        count = 0
        created = []
        for index, eq in enumerate(bookable):
            for part, (day, start_h, end_h) in enumerate([(1 + index % 4, 9, 11), (2 + index % 3, 13, 15)]):
                user = requesters[(index + part) % len(requesters)]
                status = statuses_cycle[count % len(statuses_cycle)]
                reservation = models.Reservation(
                    user_id=user.id, equipment_id=eq.id, start_time=campus_slot(day, start_h),
                    end_time=campus_slot(day, end_h), purpose="Лабораторная работа", status=status,
                )
                session.add(reservation)
                created.append(reservation)
                count += 1
        # завершённые брони для статистики
        for index, eq in enumerate(bookable[:6]):
            reservation = models.Reservation(
                user_id=requesters[index % len(requesters)].id, equipment_id=eq.id,
                start_time=campus_slot(-2 - index, 10), end_time=campus_slot(-2 - index, 13),
                purpose="Практическая работа", status="approved",
            )
            session.add(reservation)
            created.append(reservation)
        await session.flush()

        # журнал согласования: кто и что решил по броням
        vice_rector = users["prorector@university.edu"]
        for reservation in created:
            if reservation.status in ("approved", "admin_approved", "rejected"):
                session.add(models.Approval(
                    subject_type="reservation", subject_id=reservation.id, step=1, role="admin",
                    action="rejected" if reservation.status == "rejected" else "approved", decided_by=admin.id,
                    comment="Нет свободного лаборанта" if reservation.status == "rejected" else None,
                ))
            if reservation.status == "approved":
                session.add(models.Approval(
                    subject_type="reservation", subject_id=reservation.id, step=2, role="vice_rector",
                    action="approved", decided_by=vice_rector.id, comment=None,
                ))

        # обращения: установка ПО, закупка, ремонт
        teacher = users["teacher@university.edu"]
        student = users["student@university.edu"]
        lab_one = (await session.execute(select(models.Laboratory).order_by(models.Laboratory.id))).scalars().first()
        samples = [
            (student, "software_install", "Установить MATLAB на ПК в лаборатории", "Нужна версия R2024b для лабораторной по обработке сигналов.", "normal", "pending", None),
            (teacher, "new_equipment", "Купить второй электронный микроскоп", "Очередь на микроскоп 2-3 недели, нужен второй прибор для практикумов.", "high", "admin_approved", 4500000),
            (teacher, "repair", "Отремонтировать осциллограф", "Не работает второй канал, нужна диагностика.", "urgent", "in_progress", None),
            (student, "access", "Доступ к серверу вычислений", "Для дипломной работы нужен доступ на 3 месяца.", "low", "rejected", None),
        ]
        for owner, kind, title, description, priority, status, cost in samples:
            request = models.ServiceRequest(
                user_id=owner.id, request_type=kind, title=title, description=description, priority=priority,
                lab_id=lab_one.id if lab_one else None, estimated_cost=cost, status=status,
                resolution="Начата диагностика" if status == "in_progress" else None,
            )
            session.add(request)
            await session.flush()
            if status in ("admin_approved", "in_progress", "rejected"):
                session.add(models.Approval(
                    subject_type="request", subject_id=request.id, step=1, role="admin",
                    action="rejected" if status == "rejected" else "approved", decided_by=admin.id,
                    comment="Доступ выдаётся только на время практики" if status == "rejected" else None,
                ))

        for user in requesters:
            session.add(models.Notification(user_id=user.id, message="Добро пожаловать в систему бронирования оборудования!"))
            session.add(models.Notification(user_id=user.id, message="Бронировать можно с 08:00 до 20:00 по времени вуза."))
        await session.commit()
    print("Демо-данные добавлены: пользователи (в т.ч. проректор), лаборатории, оборудование, брони, согласования, обращения.")


if __name__ == "__main__":
    asyncio.run(seed())
