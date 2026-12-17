"""Ограничения целостности на уровне БД (CHECK, UNIQUE, составные ключи)."""
from datetime import datetime

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from app import models

pytestmark = [pytest.mark.integration, pytest.mark.negative]

T1, T2 = datetime(2030, 1, 1, 10), datetime(2030, 1, 1, 12)


async def _add(session_factory, *objects):
    async with session_factory() as session:
        session.add_all(objects)
        await session.commit()


async def test_reservation_end_must_be_after_start(session_factory):
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.Reservation(user_id=1, equipment_id=1, start_time=T2, end_time=T1, status="pending"))


async def test_reservation_status_is_restricted(session_factory):
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.Reservation(user_id=1, equipment_id=1, start_time=T1, end_time=T2, status="unknown"))


async def test_user_role_is_restricted(session_factory):
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.User(email="x@x.kz", password_hash="h", role="hacker"))


async def test_user_email_is_unique(session_factory):
    await _add(session_factory, models.User(email="u@x.kz", password_hash="h", role="student"))
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.User(email="u@x.kz", password_hash="h", role="student"))


async def test_laboratory_name_and_room_pair_is_unique(session_factory):
    await _add(session_factory, models.Laboratory(name="Физика", room_number="1"))
    await _add(session_factory, models.Laboratory(name="Физика", room_number="2"))  # другой кабинет допустим
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.Laboratory(name="Физика", room_number="1"))


async def test_equipment_serial_number_is_unique(session_factory):
    await _add(session_factory, models.Equipment(name="A", serial_number="SN1"))
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.Equipment(name="B", serial_number="SN1"))


async def test_user_profile_is_one_to_one(session_factory):
    await _add(session_factory, models.User(email="p@x.kz", password_hash="h", role="student"))
    await _add(session_factory, models.UserProfile(user_id=1, full_name="Первый"))
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.UserProfile(user_id=1, full_name="Второй"))


async def test_manager_link_pair_is_unique(session_factory):
    async with session_factory() as session:
        await session.execute(insert(models.laboratory_managers).values(laboratory_id=1, user_id=1))
        await session.commit()
    with pytest.raises(IntegrityError):
        async with session_factory() as session:
            await session.execute(insert(models.laboratory_managers).values(laboratory_id=1, user_id=1))
            await session.commit()


async def test_maintenance_period_is_checked(session_factory):
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.Maintenance(equipment_id=1, start_time=T2, end_time=T1))


# ---------- согласование и обращения ----------

async def test_new_role_and_reservation_status_are_allowed(session_factory):
    await _add(session_factory, models.User(email="vr@x.kz", password_hash="h", role="vice_rector"))
    await _add(session_factory, models.Reservation(user_id=1, equipment_id=1, start_time=T1, end_time=T2, status="admin_approved"))


@pytest.mark.parametrize(
    "fields",
    [{"request_type": "buy_a_car"}, {"priority": "asap"}, {"status": "weird"}],
    ids=["type", "priority", "status"],
)
async def test_service_request_values_are_restricted(session_factory, fields):
    values = {"user_id": 1, "request_type": "other", "title": "t", "description": "d", "priority": "normal", "status": "pending", **fields}
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.ServiceRequest(**values))


@pytest.mark.parametrize("fields", [{"subject_type": "order"}, {"action": "maybe"}], ids=["subject", "action"])
async def test_approval_values_are_restricted(session_factory, fields):
    values = {"subject_type": "reservation", "subject_id": 1, "step": 1, "role": "admin", "action": "approved", "decided_by": 1, **fields}
    with pytest.raises(IntegrityError):
        await _add(session_factory, models.Approval(**values))
