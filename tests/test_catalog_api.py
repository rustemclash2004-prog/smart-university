"""Лаборатории, оборудование, обслуживание, ответственные (CRUD, права, ограничения)."""
import pytest

from tests.helpers import slot

pytestmark = [pytest.mark.integration, pytest.mark.api]


# ---------- лаборатории ----------

async def test_admin_crud_laboratory(client, admin_headers):
    created = await client.post(
        "/api/v1/laboratories", json={"name": "Химия", "room_number": "215", "description": "Основная"}, headers=admin_headers
    )
    assert created.status_code == 201
    lab_id = created.json()["id"]
    assert (await client.get(f"/api/v1/laboratories/{lab_id}")).json()["name"] == "Химия"
    patched = await client.patch(f"/api/v1/laboratories/{lab_id}", json={"room_number": "216"}, headers=admin_headers)
    assert patched.status_code == 200 and patched.json()["room_number"] == "216" and patched.json()["name"] == "Химия"
    assert (await client.delete(f"/api/v1/laboratories/{lab_id}", headers=admin_headers)).status_code == 204
    assert (await client.get(f"/api/v1/laboratories/{lab_id}")).status_code == 404


@pytest.mark.auth
@pytest.mark.negative
async def test_student_cannot_modify_catalog(client, student_headers, lab_id, equipment_id):
    assert (await client.post("/api/v1/laboratories", json={"name": "X", "room_number": "1"}, headers=student_headers)).status_code == 403
    assert (await client.patch(f"/api/v1/laboratories/{lab_id}", json={"name": "Y"}, headers=student_headers)).status_code == 403
    assert (await client.delete(f"/api/v1/laboratories/{lab_id}", headers=student_headers)).status_code == 403
    assert (await client.post("/api/v1/equipment", json={"name": "Весы"}, headers=student_headers)).status_code == 403
    assert (await client.patch(f"/api/v1/equipment/{equipment_id}", json={"name": "Z"}, headers=student_headers)).status_code == 403
    assert (await client.delete(f"/api/v1/equipment/{equipment_id}", headers=student_headers)).status_code == 403


@pytest.mark.negative
async def test_duplicate_laboratory_returns_409(client, admin_headers, lab_id):
    response = await client.post("/api/v1/laboratories", json={"name": "Физика", "room_number": "302"}, headers=admin_headers)
    assert response.status_code == 409


@pytest.mark.negative
async def test_laboratory_validation_errors(client, admin_headers, lab_id):
    assert (await client.post("/api/v1/laboratories", json={"name": "", "room_number": "1"}, headers=admin_headers)).status_code == 422
    assert (await client.patch(f"/api/v1/laboratories/{lab_id}", json={"name": None}, headers=admin_headers)).status_code == 422
    assert (await client.get("/api/v1/laboratories/9999")).status_code == 404


@pytest.mark.negative
async def test_cannot_delete_laboratory_with_equipment(client, admin_headers, lab_id, equipment_id):
    response = await client.delete(f"/api/v1/laboratories/{lab_id}", headers=admin_headers)
    assert response.status_code == 409


async def test_laboratory_search_and_pagination(client, admin_headers, lab_id):
    await client.post("/api/v1/laboratories", json={"name": "Химия", "room_number": "1"}, headers=admin_headers)
    found = await client.get("/api/v1/laboratories", params={"q": "Хим"})
    assert [lab["name"] for lab in found.json()] == ["Химия"]
    page = await client.get("/api/v1/laboratories", params={"limit": 1})
    assert len(page.json()) == 1 and page.headers["X-Total-Count"] == "2"


# ---------- оборудование ----------

async def test_equipment_crud_and_filters(client, admin_headers, lab_id, equipment_id):
    await client.post("/api/v1/equipment", json={"name": "Осциллограф"}, headers=admin_headers)
    assert len((await client.get("/api/v1/equipment")).json()) == 2
    assert len((await client.get("/api/v1/equipment", params={"lab_id": lab_id})).json()) == 1
    assert [e["name"] for e in (await client.get("/api/v1/equipment", params={"q": "Осцил"})).json()] == ["Осциллограф"]
    patched = await client.patch(f"/api/v1/equipment/{equipment_id}", json={"description": None, "name": "Микроскоп-2"}, headers=admin_headers)
    assert patched.status_code == 200 and patched.json()["description"] is None and patched.json()["name"] == "Микроскоп-2"
    assert (await client.delete(f"/api/v1/equipment/{equipment_id}", headers=admin_headers)).status_code == 204
    assert (await client.get(f"/api/v1/equipment/{equipment_id}")).status_code == 404


@pytest.mark.negative
async def test_equipment_unknown_references_return_404(client, admin_headers):
    assert (await client.post("/api/v1/equipment", json={"name": "A", "lab_id": 9999}, headers=admin_headers)).status_code == 404
    assert (await client.post("/api/v1/equipment", json={"name": "A", "status_id": 9999}, headers=admin_headers)).status_code == 404


@pytest.mark.negative
async def test_duplicate_serial_number_returns_409(client, admin_headers):
    payload = {"name": "A", "serial_number": "SN-1"}
    assert (await client.post("/api/v1/equipment", json=payload, headers=admin_headers)).status_code == 201
    assert (await client.post("/api/v1/equipment", json={**payload, "name": "B"}, headers=admin_headers)).status_code == 409


@pytest.mark.negative
async def test_cannot_delete_equipment_with_reservations(client, admin_headers, student_id, equipment_id, book):
    start, end = slot()
    assert (await book(student_id, equipment_id, start, end)).status_code == 201
    assert (await client.delete(f"/api/v1/equipment/{equipment_id}", headers=admin_headers)).status_code == 409


async def test_equipment_statuses_reference_data(client):
    response = await client.get("/api/v1/equipment-statuses")
    assert response.status_code == 200
    assert {s["code"] for s in response.json()} == {"available", "maintenance", "out_of_service"}


async def test_unavailable_equipment_cannot_be_booked(client, admin_headers, student_id, equipment_id, book):
    statuses = {s["code"]: s["id"] for s in (await client.get("/api/v1/equipment-statuses")).json()}
    await client.patch(f"/api/v1/equipment/{equipment_id}", json={"status_id": statuses["out_of_service"]}, headers=admin_headers)
    start, end = slot()
    response = await book(student_id, equipment_id, start, end)
    assert response.status_code == 409
    assert response.json()["error"]["details"]["equipment_status"] == "out_of_service"


# ---------- поиск свободного оборудования ----------

async def test_find_available_equipment_excludes_busy_maintenance_and_unavailable(
    client, admin_headers, student_id, equipment_id, book
):
    busy_id = equipment_id
    free_id = (await client.post("/api/v1/equipment", json={"name": "Свободный"}, headers=admin_headers)).json()["id"]
    maint_id = (await client.post("/api/v1/equipment", json={"name": "На ТО"}, headers=admin_headers)).json()["id"]
    broken_id = (await client.post("/api/v1/equipment", json={"name": "Сломан"}, headers=admin_headers)).json()["id"]
    statuses = {s["code"]: s["id"] for s in (await client.get("/api/v1/equipment-statuses")).json()}
    await client.patch(f"/api/v1/equipment/{broken_id}", json={"status_id": statuses["out_of_service"]}, headers=admin_headers)

    start, end = slot(hour=10, hours=2)
    await book(student_id, busy_id, start, end)
    await client.post(f"/api/v1/equipment/{maint_id}/maintenance", json={"start_time": start, "end_time": end}, headers=admin_headers)

    result = await client.get("/api/v1/equipment/available", params={"start": start, "end": end})
    assert result.status_code == 200
    assert [e["id"] for e in result.json()] == [free_id]

    other_start, other_end = slot(hour=14, hours=1)  # в другое время всё, кроме сломанного, свободно
    later = await client.get("/api/v1/equipment/available", params={"start": other_start, "end": other_end})
    assert {e["id"] for e in later.json()} == {busy_id, free_id, maint_id}


@pytest.mark.negative
async def test_find_available_with_invalid_interval_returns_400(client):
    start, end = slot()
    assert (await client.get("/api/v1/equipment/available", params={"start": end, "end": start})).status_code == 400
    assert (await client.get("/api/v1/equipment/available")).status_code == 422


# ---------- обслуживание ----------

async def test_maintenance_blocks_reservations_and_shows_in_availability(
    client, admin_headers, student_id, equipment_id, book
):
    start, end = slot(hour=10, hours=2)
    created = await client.post(
        f"/api/v1/equipment/{equipment_id}/maintenance",
        json={"start_time": start, "end_time": end, "description": "Калибровка"}, headers=admin_headers,
    )
    assert created.status_code == 201 and created.json()["equipment_id"] == equipment_id
    blocked = await book(student_id, equipment_id, start, end)
    assert blocked.status_code == 409 and blocked.json()["error"]["details"]["conflict_with"] == "maintenance"

    day = start[:10]
    availability = await client.get(f"/api/v1/equipment/{equipment_id}/availability", params={"date": day})
    assert availability.json()["busy"][0]["status"] == "maintenance"

    listed = await client.get(f"/api/v1/equipment/{equipment_id}/maintenance")
    assert len(listed.json()) == 1
    assert (await client.delete(f"/api/v1/maintenance/{created.json()['id']}", headers=admin_headers)).status_code == 204
    assert (await book(student_id, equipment_id, start, end)).status_code == 201


@pytest.mark.negative
async def test_maintenance_over_existing_reservation_returns_409(client, admin_headers, student_id, equipment_id, book):
    start, end = slot()
    await book(student_id, equipment_id, start, end)
    response = await client.post(
        f"/api/v1/equipment/{equipment_id}/maintenance", json={"start_time": start, "end_time": end}, headers=admin_headers
    )
    assert response.status_code == 409


@pytest.mark.negative
@pytest.mark.auth
async def test_maintenance_validation_and_permissions(client, admin_headers, student_headers, equipment_id):
    start, end = slot()
    url = f"/api/v1/equipment/{equipment_id}/maintenance"
    assert (await client.post(url, json={"start_time": start, "end_time": end}, headers=student_headers)).status_code == 403
    assert (await client.post(url, json={"start_time": end, "end_time": start}, headers=admin_headers)).status_code == 400
    assert (await client.post("/api/v1/equipment/9999/maintenance", json={"start_time": start, "end_time": end}, headers=admin_headers)).status_code == 404
    assert (await client.get("/api/v1/equipment/9999/maintenance")).status_code == 404
    assert (await client.delete("/api/v1/maintenance/9999", headers=admin_headers)).status_code == 404


# ---------- ответственные за лабораторию (M:N) ----------

async def test_laboratory_managers_many_to_many(client, admin_headers, student_headers, lab_id, teacher_id, student_id):
    url = f"/api/v1/laboratories/{lab_id}/managers"
    assert (await client.put(f"{url}/{teacher_id}", headers=admin_headers)).status_code == 204
    assert (await client.put(f"{url}/{teacher_id}", headers=admin_headers)).status_code == 204  # идемпотентно
    assert (await client.put(f"{url}/{student_id}", headers=admin_headers)).status_code == 204
    managers = await client.get(url, headers=student_headers)
    assert {m["id"] for m in managers.json()} == {teacher_id, student_id}
    assert (await client.delete(f"{url}/{student_id}", headers=admin_headers)).status_code == 204
    assert len((await client.get(url, headers=student_headers)).json()) == 1


@pytest.mark.negative
async def test_laboratory_managers_errors(client, admin_headers, student_headers, lab_id, student_id):
    url = f"/api/v1/laboratories/{lab_id}/managers"
    assert (await client.put(f"{url}/9999", headers=admin_headers)).status_code == 404
    assert (await client.put(f"/api/v1/laboratories/9999/managers/{student_id}", headers=admin_headers)).status_code == 404
    assert (await client.delete(f"{url}/{student_id}", headers=admin_headers)).status_code == 404
    assert (await client.put(f"{url}/{student_id}", headers=student_headers)).status_code == 403
    assert (await client.get(url)).status_code == 401
