"""Конкурентное бронирование и сквозные сценарии (E2E / приёмочные)."""
import asyncio

import pytest

from tests.helpers import slot

pytestmark = pytest.mark.integration


@pytest.mark.concurrency
@pytest.mark.regression
async def test_parallel_requests_cannot_double_book_the_same_slot(client, equipment_id):
    """Главное бизнес-правило: при одновременных запросах побеждает ровно один."""
    user_ids = []
    for index in range(8):
        created = await client.post("/api/v1/users", json={"email": f"user{index}@university.edu", "password": "securepassword123"})
        user_ids.append(created.json()["id"])

    start, end = slot()
    responses = await asyncio.gather(*[
        client.post("/api/v1/reservations", json={"user_id": uid, "equipment_id": equipment_id, "start_time": start, "end_time": end})
        for uid in user_ids
    ])
    assert sorted(r.status_code for r in responses) == [201] + [409] * 7

    active = await client.get("/api/v1/reservations", params={"equipment_id": equipment_id})
    assert len(active.json()) == 1


@pytest.mark.concurrency
async def test_parallel_requests_for_different_slots_all_succeed(client, equipment_id):
    user_ids = []
    for index in range(4):
        created = await client.post("/api/v1/users", json={"email": f"slot{index}@university.edu", "password": "securepassword123"})
        user_ids.append(created.json()["id"])
    responses = await asyncio.gather(*[
        client.post("/api/v1/reservations", json={
            "user_id": uid, "equipment_id": equipment_id,
            "start_time": slot(hour=8 + index * 2, hours=2)[0], "end_time": slot(hour=8 + index * 2, hours=2)[1],
        })
        for index, uid in enumerate(user_ids)
    ])
    assert [r.status_code for r in responses] == [201] * 4


@pytest.mark.e2e
@pytest.mark.acceptance
async def test_full_booking_journey_with_tokens(client, admin_headers, equipment_id):
    """Дано: каталог создан администратором. Когда студент находит свободное время, бронирует,
    администратор подтверждает, а студент отменяет. Тогда статусы, уведомления и доступность корректны."""
    register = await client.post("/api/v1/users", json={"email": "journey@university.edu", "password": "securepassword123"})
    assert register.status_code == 201
    login = await client.post("/api/v1/auth/login", data={"username": "journey@university.edu", "password": "securepassword123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    start, end = slot(hour=10, hours=2)
    free = await client.get("/api/v1/equipment/available", params={"start": start, "end": end})
    assert equipment_id in [e["id"] for e in free.json()]

    booked = await client.post("/api/v1/reservations", json={"equipment_id": equipment_id, "start_time": start, "end_time": end}, headers=headers)
    assert booked.status_code == 201 and booked.json()["status"] == "pending"
    reservation_id = booked.json()["id"]

    taken = await client.get("/api/v1/equipment/available", params={"start": start, "end": end})
    assert equipment_id not in [e["id"] for e in taken.json()]

    pending = await client.get("/api/v1/reservations", params={"status": "pending"}, headers=admin_headers)
    assert [r["id"] for r in pending.json()] == [reservation_id]
    approved = await client.patch(f"/api/v1/reservations/{reservation_id}/status", json={"status": "approved"}, headers=admin_headers)
    assert approved.json()["status"] == "approved"

    notes = await client.get("/api/v1/notifications", headers=headers)
    assert len(notes.json()) == 1 and "одобрена" in notes.json()[0]["message"]

    assert (await client.delete(f"/api/v1/reservations/{reservation_id}", headers=headers)).status_code == 204
    again = await client.get("/api/v1/equipment/available", params={"start": start, "end": end})
    assert equipment_id in [e["id"] for e in again.json()]
    history = await client.get("/api/v1/reservations", headers=headers)
    assert [r["status"] for r in history.json()] == ["cancelled"]


@pytest.mark.e2e
@pytest.mark.acceptance
async def test_maintenance_scenario_blocks_booking_and_search(client, admin_headers, student_id, equipment_id, book):
    """Дано: администратор планирует обслуживание. Тогда оборудование не ищется как свободное и не бронируется."""
    start, end = slot(hour=13, hours=2)
    await client.post(f"/api/v1/equipment/{equipment_id}/maintenance", json={"start_time": start, "end_time": end}, headers=admin_headers)
    assert (await book(student_id, equipment_id, start, end)).status_code == 409
    free = await client.get("/api/v1/equipment/available", params={"start": start, "end": end})
    assert free.json() == []
    other_start, other_end = slot(hour=9, hours=2)
    assert (await book(student_id, equipment_id, other_start, other_end)).status_code == 201


@pytest.mark.e2e
@pytest.mark.acceptance
async def test_strict_mode_journey_protects_foreign_data(
    client, strict_auth, admin_headers, student_headers, other_student_headers, equipment_id, book
):
    start, end = slot()
    reservation_id = (await book(None, equipment_id, start, end, headers=student_headers)).json()["id"]
    assert (await client.delete(f"/api/v1/reservations/{reservation_id}", headers=other_student_headers)).status_code == 403
    assert (await client.patch(f"/api/v1/reservations/{reservation_id}/status", json={"status": "approved"}, headers=student_headers)).status_code == 403
    assert (await client.patch(f"/api/v1/reservations/{reservation_id}/status", json={"status": "approved"}, headers=admin_headers)).status_code == 200
