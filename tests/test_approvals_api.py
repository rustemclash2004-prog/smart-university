"""Двухшаговое согласование броней: администратор (шаг 1), затем проректор (шаг 2)."""
import pytest

from app.config import settings
from tests.helpers import day_str, slot

pytestmark = [pytest.mark.integration, pytest.mark.api]


async def decide(client, reservation_id, headers, status="approved", comment=None):
    body = {"status": status}
    if comment:
        body["comment"] = comment
    return await client.patch(f"/api/v1/reservations/{reservation_id}/status", json=body, headers=headers)


async def make_reservation(book, user_id, equipment_id, hour=10):
    start, end = slot(hour=hour)
    response = await book(user_id, equipment_id, start, end)
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.mark.acceptance
async def test_two_step_approval_happy_path(
    client, two_step, student_id, admin_headers, vice_rector_headers, equipment_id, book
):
    """Дано: бронь студента. Когда администратор, а затем проректор согласуют, тогда бронь approved,
    автор получает уведомления на каждом шаге, а проректор узнаёт о заявке после шага администратора."""
    reservation_id = await make_reservation(book, student_id, equipment_id)
    created = (await client.get(f"/api/v1/reservations/{reservation_id}")).json()
    assert created["status"] == "pending" and created["awaiting_role"] == "admin"

    step1 = await decide(client, reservation_id, admin_headers)
    assert step1.status_code == 200
    assert step1.json()["status"] == "admin_approved" and step1.json()["awaiting_role"] == "vice_rector"
    notes = (await client.get("/api/v1/notifications", params={"user_id": student_id})).json()
    assert "передана проректору" in notes[0]["message"]
    for_vice_rector = (await client.get("/api/v1/notifications", headers=vice_rector_headers)).json()
    assert len(for_vice_rector) == 1 and "ждёт вашего решения" in for_vice_rector[0]["message"]

    step2 = await decide(client, reservation_id, vice_rector_headers)
    assert step2.status_code == 200 and step2.json()["status"] == "approved" and step2.json()["awaiting_role"] is None
    notes = (await client.get("/api/v1/notifications", params={"user_id": student_id})).json()
    assert "одобрена" in notes[0]["message"]

    history = (await client.get(f"/api/v1/reservations/{reservation_id}/approvals", headers=admin_headers)).json()
    assert [(h["step"], h["role"], h["action"]) for h in history] == [(1, "admin", "approved"), (2, "vice_rector", "approved")]
    assert history[0]["decided_by_email"] == "admin@university.edu"
    assert history[1]["decided_by_email"] == "prorector@university.edu"


@pytest.mark.negative
@pytest.mark.auth
async def test_each_step_is_available_only_to_its_role(
    client, two_step, student_id, student_headers, admin_headers, vice_rector_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    early = await decide(client, reservation_id, vice_rector_headers)  # проректор не может раньше администратора
    assert early.status_code == 403 and early.json()["error"]["details"]["required_role"] == "admin"
    assert (await decide(client, reservation_id, student_headers)).status_code == 403
    assert (await decide(client, reservation_id, admin_headers)).status_code == 200
    again = await decide(client, reservation_id, admin_headers)  # администратор не подтверждает за проректора
    assert again.status_code == 403 and again.json()["error"]["details"]["required_role"] == "vice_rector"


async def test_admin_rejection_ends_flow_notifies_with_reason_and_frees_slot(
    client, two_step, student_id, other_student_id, admin_headers, vice_rector_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    rejected = await decide(client, reservation_id, admin_headers, "rejected", "Нет свободного лаборанта")
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    message = (await client.get("/api/v1/notifications", params={"user_id": student_id})).json()[0]["message"]
    assert "отклонена" in message and "Нет свободного лаборанта" in message
    assert (await decide(client, reservation_id, vice_rector_headers)).status_code == 409  # уже обработана
    start, end = slot()
    assert (await book(other_student_id, equipment_id, start, end)).status_code == 201


async def test_vice_rector_can_reject_with_reason(
    client, two_step, student_id, admin_headers, vice_rector_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    await decide(client, reservation_id, admin_headers)
    rejected = await decide(client, reservation_id, vice_rector_headers, "rejected", "Бюджет на этот месяц исчерпан")
    assert rejected.json()["status"] == "rejected"
    history = rejected.json()["approvals"]
    assert [h["action"] for h in history] == ["approved", "rejected"] and history[1]["comment"] == "Бюджет на этот месяц исчерпан"
    message = (await client.get("/api/v1/notifications", params={"user_id": student_id})).json()[0]["message"]
    assert "проректор" in message and "Бюджет на этот месяц исчерпан" in message


@pytest.mark.regression
async def test_admin_approved_reservation_still_blocks_the_time(
    client, two_step, student_id, other_student_id, admin_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    await decide(client, reservation_id, admin_headers)
    start, end = slot()
    assert (await book(other_student_id, equipment_id, start, end)).status_code == 409
    busy = (await client.get(f"/api/v1/equipment/{equipment_id}/availability", params={"date": day_str()})).json()["busy"]
    assert [b["status"] for b in busy] == ["admin_approved"]
    assert (await client.delete(f"/api/v1/reservations/{reservation_id}", params={"user_id": student_id})).status_code == 204
    assert (await book(other_student_id, equipment_id, start, end)).status_code == 201


async def test_reschedule_restarts_the_approval_chain(
    client, two_step, student_id, admin_headers, vice_rector_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    await decide(client, reservation_id, admin_headers)
    await decide(client, reservation_id, vice_rector_headers)
    new_start, new_end = slot(hour=15)
    moved = await client.patch(
        f"/api/v1/reservations/{reservation_id}", params={"user_id": student_id},
        json={"start_time": new_start, "end_time": new_end},
    )
    assert moved.json()["status"] == "pending" and moved.json()["awaiting_role"] == "admin"
    assert moved.json()["approvals"] == []  # прошлый цикл не показывается
    assert (await decide(client, reservation_id, admin_headers)).json()["status"] == "admin_approved"


async def test_awaiting_me_filter_shows_only_items_for_my_step(
    client, two_step, student_id, student_headers, admin_headers, vice_rector_headers, equipment_id, book
):
    first = await make_reservation(book, student_id, equipment_id, hour=9)
    second = await make_reservation(book, student_id, equipment_id, hour=13)
    await decide(client, second, admin_headers)
    mine_admin = await client.get("/api/v1/reservations", params={"awaiting_me": "true"}, headers=admin_headers)
    mine_vice = await client.get("/api/v1/reservations", params={"awaiting_me": "true"}, headers=vice_rector_headers)
    assert [r["id"] for r in mine_admin.json()] == [first]
    assert [r["id"] for r in mine_vice.json()] == [second]
    assert (await client.get("/api/v1/reservations", params={"awaiting_me": "true"}, headers=student_headers)).status_code == 403
    assert (await client.get("/api/v1/reservations", params={"awaiting_me": "true"})).status_code == 401


@pytest.mark.auth
async def test_vice_rector_reads_everything_but_cannot_change_foreign_reservations(
    client, two_step, student_id, vice_rector_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    assert len((await client.get("/api/v1/reservations", headers=vice_rector_headers)).json()) == 1
    assert (await client.get(f"/api/v1/reservations/{reservation_id}", headers=vice_rector_headers)).status_code == 200
    assert (await client.delete(f"/api/v1/reservations/{reservation_id}", headers=vice_rector_headers)).status_code == 403
    assert (await client.get("/api/v1/notifications", params={"user_id": student_id}, headers=vice_rector_headers)).status_code == 403


async def test_statistics_count_only_fully_approved_reservations(
    client, two_step, student_id, admin_headers, vice_rector_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    params = {"date_from": day_str(), "date_to": day_str()}
    await decide(client, reservation_id, admin_headers)
    mid = (await client.get("/api/v1/statistics/equipment-usage", params=params, headers=admin_headers)).json()
    assert mid["total_booked_hours"] == 0
    await decide(client, reservation_id, vice_rector_headers)
    final = (await client.get("/api/v1/statistics/equipment-usage", params=params, headers=admin_headers)).json()
    assert final["total_booked_hours"] == 2.0


@pytest.mark.auth
async def test_vice_rector_role_cannot_be_self_registered_but_admin_can_assign_it(client, admin_headers, student_id):
    forbidden = await client.post("/api/v1/users", json={"email": "vr@university.edu", "password": "securepassword123", "role": "vice_rector"})
    assert forbidden.status_code == 422
    assigned = await client.patch(f"/api/v1/users/{student_id}/role", json={"role": "vice_rector"}, headers=admin_headers)
    assert assigned.status_code == 200 and assigned.json()["role"] == "vice_rector"


async def test_single_step_mode_admin_approves_directly(client, student_id, admin_headers, equipment_id, book):
    assert settings.require_vice_rector_approval is False
    reservation_id = await make_reservation(book, student_id, equipment_id)
    approved = await decide(client, reservation_id, admin_headers)
    assert approved.json()["status"] == "approved" and approved.json()["awaiting_role"] is None


async def test_leftover_admin_approved_item_is_finished_by_admin_after_disabling_second_step(
    client, two_step, monkeypatch, student_id, admin_headers, equipment_id, book
):
    reservation_id = await make_reservation(book, student_id, equipment_id)
    await decide(client, reservation_id, admin_headers)
    monkeypatch.setattr(settings, "require_vice_rector_approval", False)
    assert (await decide(client, reservation_id, admin_headers)).json()["status"] == "approved"
