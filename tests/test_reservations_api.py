"""Бронирование: создание, конфликты, границы, перенос, отмена, подтверждение, уведомления, статистика."""
import pytest

from tests.helpers import day_str, slot

pytestmark = [pytest.mark.integration, pytest.mark.api]


# ---------- создание ----------

@pytest.mark.regression
async def test_create_reservation_anonymous_mode_is_pending(client, student_id, equipment_id, book):
    start, end = slot()
    response = await book(student_id, equipment_id, start, end, purpose="Лабораторная №3")
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "pending" and data["user_id"] == student_id
    assert data["equipment_id"] == equipment_id and data["purpose"] == "Лабораторная №3"


@pytest.mark.auth
async def test_create_reservation_with_token_uses_token_identity(client, student_id, student_headers, equipment_id, book):
    start, end = slot()
    response = await book(None, equipment_id, start, end, headers=student_headers)
    assert response.status_code == 201 and response.json()["user_id"] == student_id


@pytest.mark.regression
@pytest.mark.negative
async def test_time_conflict_returns_409_with_details(client, student_id, other_student_id, equipment_id, book):
    start, end = slot(hour=10, hours=2)
    assert (await book(student_id, equipment_id, start, end)).status_code == 201
    same = await book(other_student_id, equipment_id, start, end)
    assert same.status_code == 409
    assert same.json()["error"]["code"] == "CONFLICT"
    assert same.json()["error"]["details"]["conflict_with"] == "reservation"
    partial_start, partial_end = slot(hour=11, hours=2)
    assert (await book(other_student_id, equipment_id, partial_start, partial_end)).status_code == 409
    inner_start, inner_end = slot(hour=10, minute=30, hours=1)
    assert (await book(other_student_id, equipment_id, inner_start, inner_end)).status_code == 409


@pytest.mark.boundary
async def test_adjacent_reservations_are_allowed(client, student_id, other_student_id, equipment_id, book):
    s1, e1 = slot(hour=10, hours=2)
    s2, e2 = slot(hour=12, hours=2)
    s0, e0 = slot(hour=8, hours=2)
    assert (await book(student_id, equipment_id, s1, e1)).status_code == 201
    assert (await book(other_student_id, equipment_id, s2, e2)).status_code == 201
    assert (await book(other_student_id, equipment_id, s0, e0)).status_code == 201


async def test_same_slot_on_different_equipment_is_allowed(client, admin_headers, student_id, equipment_id, book):
    other = (await client.post("/api/v1/equipment", json={"name": "Осциллограф"}, headers=admin_headers)).json()["id"]
    start, end = slot()
    assert (await book(student_id, equipment_id, start, end)).status_code == 201
    assert (await book(student_id, other, start, end)).status_code == 201


@pytest.mark.negative
@pytest.mark.boundary
@pytest.mark.parametrize(
    ("hour", "hours"),
    [(10, 0), (7, 2), (19, 2), (20, 1), (6, 1), (22, 3)],
    ids=["zero-length", "starts-before-8", "ends-after-20", "starts-at-20", "early-morning", "crosses-midnight"],
)
async def test_invalid_intervals_return_400(client, student_id, equipment_id, book, hour, hours):
    start, end = slot(hour=hour, hours=hours)
    assert (await book(student_id, equipment_id, start, end)).status_code == 400


@pytest.mark.boundary
@pytest.mark.parametrize(("hour", "hours"), [(8, 1), (19, 1), (8, 12)], ids=["opens-at-8", "closes-at-20", "whole-day"])
async def test_boundaries_of_work_hours_are_accepted(client, student_id, equipment_id, book, hour, hours):
    start, end = slot(hour=hour, hours=hours)
    assert (await book(student_id, equipment_id, start, end)).status_code == 201


@pytest.mark.negative
async def test_reversed_and_past_intervals_return_400(client, student_id, equipment_id, book):
    start, end = slot()
    assert (await book(student_id, equipment_id, end, start)).status_code == 400
    past_start, past_end = slot(days_ahead=-2)
    response = await book(student_id, equipment_id, past_start, past_end)
    assert response.status_code == 400 and response.json()["error"]["code"] == "BUSINESS_RULE_VIOLATION"


@pytest.mark.negative
async def test_unknown_user_or_equipment_returns_404(client, student_id, equipment_id, book):
    start, end = slot()
    assert (await book(student_id, 9999, start, end)).status_code == 404
    assert (await book(9999, equipment_id, start, end)).status_code == 404


@pytest.mark.negative
async def test_missing_user_id_without_token_returns_422(client, equipment_id, book):
    start, end = slot()
    assert (await book(None, equipment_id, start, end)).status_code == 422


@pytest.mark.negative
async def test_payload_validation_errors_use_error_format(client, student_id):
    response = await client.post("/api/v1/reservations", json={"user_id": student_id, "equipment_id": "abc"})
    assert response.status_code == 422
    errors = response.json()["error"]["details"]["errors"]
    assert {e["loc"][-1] for e in errors} >= {"equipment_id", "start_time", "end_time"}


async def test_timezone_aware_input_is_converted_to_utc(client, student_id, equipment_id, book):
    start, end = slot(hour=10, hours=2)
    response = await book(student_id, equipment_id, start + "+00:00", end + "+00:00")
    assert response.status_code == 201 and response.json()["start_time"] == start


# ---------- чтение и история ----------

async def test_history_filters_and_get_by_id(client, student_id, other_student_id, equipment_id, book):
    s1, e1 = slot(hour=10)
    s2, e2 = slot(hour=14)
    first = (await book(student_id, equipment_id, s1, e1)).json()
    await book(other_student_id, equipment_id, s2, e2)

    assert len((await client.get("/api/v1/reservations")).json()) == 2
    mine = await client.get("/api/v1/reservations", params={"user_id": student_id})
    assert [r["id"] for r in mine.json()] == [first["id"]] and mine.headers["X-Total-Count"] == "1"
    assert (await client.get("/api/v1/reservations", params={"status": "approved"})).json() == []
    assert len((await client.get("/api/v1/reservations", params={"equipment_id": equipment_id})).json()) == 2
    day = (await client.get("/api/v1/reservations", params={"date_from": day_str(), "date_to": day_str()})).json()
    assert len(day) == 2
    assert (await client.get("/api/v1/reservations", params={"date_from": day_str(5)})).json() == []
    assert (await client.get(f"/api/v1/reservations/{first['id']}")).status_code == 200
    assert (await client.get("/api/v1/reservations/9999")).status_code == 404
    assert (await client.get("/api/v1/reservations", params={"status": "bogus"})).status_code == 422


# ---------- отмена и перенос ----------

@pytest.mark.regression
async def test_cancel_reservation_frees_slot_and_keeps_history(client, student_id, other_student_id, equipment_id, book):
    start, end = slot()
    reservation = (await book(student_id, equipment_id, start, end)).json()
    response = await client.delete(f"/api/v1/reservations/{reservation['id']}", params={"user_id": student_id})
    assert response.status_code == 204
    assert (await client.get(f"/api/v1/reservations/{reservation['id']}")).json()["status"] == "cancelled"
    assert (await book(other_student_id, equipment_id, start, end)).status_code == 201


@pytest.mark.negative
async def test_cancel_errors(client, student_id, other_student_id, equipment_id, book):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    url = f"/api/v1/reservations/{reservation_id}"
    assert (await client.delete(url, params={"user_id": other_student_id})).status_code == 403  # чужая бронь
    assert (await client.delete(url)).status_code == 422  # не указано, кто отменяет
    assert (await client.delete("/api/v1/reservations/9999", params={"user_id": student_id})).status_code == 404
    assert (await client.delete(url, params={"user_id": student_id})).status_code == 204
    assert (await client.delete(url, params={"user_id": student_id})).status_code == 409  # уже отменена


async def test_admin_can_cancel_any_reservation(client, admin_headers, student_id, equipment_id, book):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    assert (await client.delete(f"/api/v1/reservations/{reservation_id}", headers=admin_headers)).status_code == 204


async def test_reschedule_moves_reservation_and_allows_overlap_with_itself(client, student_id, equipment_id, book):
    start, end = slot(hour=10, hours=2)
    reservation = (await book(student_id, equipment_id, start, end)).json()
    new_start, new_end = slot(hour=11, hours=2)  # пересекается только с самой собой
    response = await client.patch(
        f"/api/v1/reservations/{reservation['id']}", params={"user_id": student_id},
        json={"start_time": new_start, "end_time": new_end},
    )
    assert response.status_code == 200 and response.json()["start_time"] == new_start


async def test_reschedule_of_approved_reservation_returns_to_pending(client, admin_headers, student_id, equipment_id, book):
    start, end = slot(hour=10)
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    await client.patch(f"/api/v1/reservations/{reservation_id}/status", json={"status": "approved"}, headers=admin_headers)
    new_start, new_end = slot(hour=15)
    response = await client.patch(
        f"/api/v1/reservations/{reservation_id}", params={"user_id": student_id},
        json={"start_time": new_start, "end_time": new_end},
    )
    assert response.status_code == 200 and response.json()["status"] == "pending"


@pytest.mark.negative
async def test_reschedule_errors(client, student_id, other_student_id, equipment_id, book):
    s1, e1 = slot(hour=10)
    s2, e2 = slot(hour=14)
    first = (await book(student_id, equipment_id, s1, e1)).json()["id"]
    await book(other_student_id, equipment_id, s2, e2)
    url = f"/api/v1/reservations/{first}"
    assert (await client.patch(url, params={"user_id": student_id}, json={"start_time": s2, "end_time": e2})).status_code == 409
    assert (await client.patch(url, params={"user_id": other_student_id}, json={"start_time": s1, "end_time": e1})).status_code == 403
    assert (await client.patch(url, params={"user_id": student_id}, json={"start_time": e1, "end_time": s1})).status_code == 400
    await client.delete(url, params={"user_id": student_id})
    assert (await client.patch(url, params={"user_id": student_id}, json={"start_time": s1, "end_time": e1})).status_code == 409


# ---------- подтверждение и уведомления ----------

@pytest.mark.acceptance
async def test_admin_approves_reservation_and_user_gets_notification(client, student_id, admin_headers, equipment_id, book):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    response = await client.patch(
        f"/api/v1/reservations/{reservation_id}/status", json={"status": "approved"}, headers=admin_headers
    )
    assert response.status_code == 200 and response.json()["status"] == "approved"
    notes = await client.get("/api/v1/notifications", params={"user_id": student_id})
    assert len(notes.json()) == 1 and "одобрена" in notes.json()[0]["message"]
    assert "Микроскоп" in notes.json()[0]["message"]


async def test_rejected_reservation_notifies_and_frees_slot(client, student_id, other_student_id, admin_headers, equipment_id, book):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    await client.patch(f"/api/v1/reservations/{reservation_id}/status", json={"status": "rejected"}, headers=admin_headers)
    assert "отклонена" in (await client.get("/api/v1/notifications", params={"user_id": student_id})).json()[0]["message"]
    assert (await client.get("/api/v1/notifications", params={"user_id": other_student_id})).json() == []
    assert (await book(other_student_id, equipment_id, start, end)).status_code == 201


@pytest.mark.auth
@pytest.mark.negative
async def test_only_admin_can_change_status(client, student_id, student_headers, equipment_id, book):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    url = f"/api/v1/reservations/{reservation_id}/status"
    assert (await client.patch(url, json={"status": "approved"})).status_code == 401
    assert (await client.patch(url, json={"status": "approved"}, headers=student_headers)).status_code == 403


@pytest.mark.negative
async def test_status_change_errors(client, student_id, admin_headers, equipment_id, book):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    url = f"/api/v1/reservations/{reservation_id}/status"
    assert (await client.patch(url, json={"status": "pending"}, headers=admin_headers)).status_code == 422
    assert (await client.patch("/api/v1/reservations/9999/status", json={"status": "approved"}, headers=admin_headers)).status_code == 404
    assert (await client.patch(url, json={"status": "approved"}, headers=admin_headers)).status_code == 200
    again = await client.patch(url, json={"status": "rejected"}, headers=admin_headers)
    assert again.status_code == 409 and again.json()["error"]["details"]["current_status"] == "approved"


async def test_admin_sends_manual_notification(client, admin_headers, student_headers, student_id):
    ok = await client.post("/api/v1/notifications", json={"user_id": student_id, "message": "Лаборатория закрыта"}, headers=admin_headers)
    assert ok.status_code == 201
    assert (await client.post("/api/v1/notifications", json={"user_id": 9999, "message": "Привет"}, headers=admin_headers)).status_code == 404
    assert (await client.post("/api/v1/notifications", json={"user_id": student_id, "message": "Спам"}, headers=student_headers)).status_code == 403
    assert (await client.post("/api/v1/notifications", json={"user_id": student_id, "message": ""}, headers=admin_headers)).status_code == 422


# ---------- свободное время ----------

async def test_availability_shows_busy_and_free_slots(client, student_id, equipment_id, book):
    start, end = slot(hour=10, hours=2)
    await book(student_id, equipment_id, start, end)
    day = day_str()
    response = await client.get(f"/api/v1/equipment/{equipment_id}/availability", params={"date": day})
    assert response.status_code == 200
    data = response.json()
    assert len(data["busy"]) == 1 and data["utc_offset_hours"] == 0
    assert [s["start"] for s in data["free"]] == [f"{day}T08:00:00", f"{day}T12:00:00"]
    assert [s["end"] for s in data["free"]] == [f"{day}T10:00:00", f"{day}T20:00:00"]


async def test_availability_ignores_cancelled_and_unknown_equipment(client, student_id, equipment_id, book):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    await client.delete(f"/api/v1/reservations/{reservation_id}", params={"user_id": student_id})
    data = (await client.get(f"/api/v1/equipment/{equipment_id}/availability", params={"date": day_str()})).json()
    assert data["busy"] == [] and len(data["free"]) == 1
    assert (await client.get("/api/v1/equipment/9999/availability", params={"date": day_str()})).status_code == 404


# ---------- статистика ----------

async def test_usage_statistics_for_admin(client, admin_headers, student_id, equipment_id, book):
    start, end = slot(hour=10, hours=2)
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    day = day_str()
    params = {"date_from": day, "date_to": day}
    before = (await client.get("/api/v1/statistics/equipment-usage", params=params, headers=admin_headers)).json()
    assert before["total_booked_hours"] == 0  # неподтверждённые брони не учитываются
    await client.patch(f"/api/v1/reservations/{reservation_id}/status", json={"status": "approved"}, headers=admin_headers)
    report = (await client.get("/api/v1/statistics/equipment-usage", params=params, headers=admin_headers)).json()
    item = report["items"][0]
    assert item["booked_hours"] == 2.0 and item["available_hours"] == 12.0 and item["utilization_percent"] == 16.7
    assert report["total_booked_hours"] == 2.0 and report["average_utilization_percent"] == 16.7


@pytest.mark.negative
@pytest.mark.auth
async def test_statistics_permissions_and_validation(client, admin_headers, student_headers):
    url = "/api/v1/statistics/equipment-usage"
    assert (await client.get(url, headers=student_headers)).status_code == 403
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, params={"date_from": "2030-02-01", "date_to": "2030-01-01"}, headers=admin_headers)).status_code == 400
    assert (await client.get(url, params={"date_from": "2020-01-01", "date_to": "2030-01-01"}, headers=admin_headers)).status_code == 400
    assert (await client.get(url, headers=admin_headers)).status_code == 200
