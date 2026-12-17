"""Обращения: установка ПО, новое оборудование, ремонт, доступ. Согласование, исполнение, права."""
import pytest

pytestmark = [pytest.mark.integration, pytest.mark.api]

URL = "/api/v1/requests"


def payload(**overrides):
    body = {
        "request_type": "software_install", "title": "Установить MATLAB", "description": "Версия R2024b для лабораторной по сигналам",
        "priority": "normal",
    }
    body.update(overrides)
    return body


async def create(client, headers, **overrides):
    response = await client.post(URL, json=payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def decide(client, request_id, headers, status="approved", comment=None):
    body = {"status": status, **({"comment": comment} if comment else {})}
    return await client.patch(f"{URL}/{request_id}/decision", json=body, headers=headers)


async def progress(client, request_id, headers, status, resolution=None):
    body = {"status": status, **({"resolution": resolution} if resolution else {})}
    return await client.patch(f"{URL}/{request_id}/progress", json=body, headers=headers)


async def notes_of(client, user_id):
    return [n["message"] for n in (await client.get("/api/v1/notifications", params={"user_id": user_id})).json()]


# ---------- создание и проверка данных ----------

@pytest.mark.acceptance
async def test_user_submits_request_and_admin_is_notified(client, student_headers, admin_id, admin_headers):
    created = await create(client, student_headers, equipment_id=None, estimated_cost=0)
    assert created["status"] == "pending" and created["awaiting_role"] == "admin" and created["approvals"] == []
    admin_notes = (await client.get("/api/v1/notifications", headers=admin_headers)).json()
    assert len(admin_notes) == 1 and "ждёт вашего решения" in admin_notes[0]["message"]


@pytest.mark.auth
@pytest.mark.negative
async def test_creating_request_requires_token(client):
    assert (await client.post(URL, json=payload())).status_code == 401
    assert (await client.get(URL)).status_code == 401


@pytest.mark.negative
@pytest.mark.parametrize(
    "overrides",
    [{"title": "ab"}, {"description": ""}, {"request_type": "buy_a_car"}, {"priority": "asap"}, {"estimated_cost": -1}],
    ids=["short-title", "empty-description", "unknown-type", "unknown-priority", "negative-cost"],
)
async def test_request_validation_errors(client, student_headers, overrides):
    response = await client.post(URL, json=payload(**overrides), headers=student_headers)
    assert response.status_code == 422 and response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.negative
async def test_request_with_unknown_equipment_or_lab_returns_404(client, student_headers):
    assert (await client.post(URL, json=payload(equipment_id=9999), headers=student_headers)).status_code == 404
    assert (await client.post(URL, json=payload(lab_id=9999), headers=student_headers)).status_code == 404


async def test_request_can_reference_equipment_and_lab(client, student_headers, lab_id, equipment_id):
    created = await create(client, student_headers, request_type="repair", equipment_id=equipment_id, lab_id=lab_id)
    assert created["equipment_id"] == equipment_id and created["lab_id"] == lab_id


async def test_request_types_show_approval_chains(client, two_step):
    types = {t["code"]: t for t in (await client.get(f"{URL}/types")).json()}
    assert set(types) == {"software_install", "new_equipment", "repair", "access", "other"}
    assert types["new_equipment"]["chain"] == ["admin", "vice_rector"]
    assert types["software_install"]["chain"] == ["admin"]


async def test_request_types_collapse_to_one_step_when_second_step_disabled(client):
    types = {t["code"]: t for t in (await client.get(f"{URL}/types")).json()}
    assert types["new_equipment"]["chain"] == ["admin"]


# ---------- согласование ----------

@pytest.mark.e2e
@pytest.mark.acceptance
async def test_software_install_needs_only_admin_then_is_executed(client, student_id, student_headers, admin_headers):
    item = await create(client, student_headers)
    approved = await decide(client, item["id"], admin_headers)
    assert approved.json()["status"] == "approved"
    assert any("одобрено" in m for m in await notes_of(client, student_id))

    started = await progress(client, item["id"], admin_headers, "in_progress")
    assert started.json()["status"] == "in_progress"
    done = await progress(client, item["id"], admin_headers, "done", "MATLAB установлен на ПК №4")
    assert done.json()["status"] == "done" and done.json()["resolution"] == "MATLAB установлен на ПК №4"
    last = (await notes_of(client, student_id))[0]
    assert "выполнено" in last and "MATLAB установлен" in last


@pytest.mark.e2e
@pytest.mark.acceptance
async def test_new_equipment_goes_through_admin_then_vice_rector(
    client, two_step, student_id, teacher_headers, admin_headers, vice_rector_headers, teacher_id
):
    item = await create(client, teacher_headers, request_type="new_equipment", title="Купить микроскоп", estimated_cost=4500000)
    step1 = await decide(client, item["id"], admin_headers)
    assert step1.json()["status"] == "admin_approved" and step1.json()["awaiting_role"] == "vice_rector"
    vice_notes = (await client.get("/api/v1/notifications", headers=vice_rector_headers)).json()
    assert any("ждёт вашего решения" in n["message"] for n in vice_notes)
    step2 = await decide(client, item["id"], vice_rector_headers)
    assert step2.json()["status"] == "approved"
    assert [(a["role"], a["action"]) for a in step2.json()["approvals"]] == [("admin", "approved"), ("vice_rector", "approved")]
    assert (await progress(client, item["id"], admin_headers, "done", "Закупка оформлена")).json()["status"] == "done"
    assert any("Закупка оформлена" in m for m in await notes_of(client, teacher_id))


@pytest.mark.negative
@pytest.mark.auth
async def test_wrong_role_or_repeated_decision_is_rejected(client, two_step, student_headers, admin_headers, vice_rector_headers):
    software = await create(client, student_headers)
    assert (await decide(client, software["id"], student_headers)).status_code == 403
    assert (await decide(client, software["id"], vice_rector_headers)).status_code == 403  # шаг администратора
    assert (await decide(client, software["id"], admin_headers)).status_code == 200
    assert (await decide(client, software["id"], admin_headers)).status_code == 409  # одобрено, второй шаг не нужен

    purchase = await create(client, student_headers, request_type="new_equipment")
    await decide(client, purchase["id"], admin_headers)
    assert (await decide(client, purchase["id"], admin_headers)).status_code == 403  # ждёт проректора
    assert (await decide(client, 9999, admin_headers)).status_code == 404


async def test_rejection_notifies_with_reason(client, student_id, student_headers, admin_headers):
    item = await create(client, student_headers, request_type="access")
    rejected = await decide(client, item["id"], admin_headers, "rejected", "Доступ выдаётся только на время практики")
    assert rejected.json()["status"] == "rejected" and rejected.json()["approvals"][0]["comment"].startswith("Доступ")
    message = (await notes_of(client, student_id))[0]
    assert "отклонено" in message and "только на время практики" in message
    assert (await progress(client, item["id"], admin_headers, "in_progress")).status_code == 409


@pytest.mark.negative
async def test_progress_transitions_and_permissions(client, student_headers, admin_headers, vice_rector_headers):
    item = await create(client, student_headers)
    assert (await progress(client, item["id"], admin_headers, "in_progress")).status_code == 409  # ещё не одобрено
    await decide(client, item["id"], admin_headers)
    assert (await progress(client, item["id"], student_headers, "in_progress")).status_code == 403
    assert (await progress(client, item["id"], vice_rector_headers, "in_progress")).status_code == 403
    assert (await progress(client, item["id"], admin_headers, "done")).json()["status"] == "done"
    assert (await progress(client, item["id"], admin_headers, "in_progress")).status_code == 409
    assert (await client.patch(f"{URL}/{item['id']}/progress", json={"status": "approved"}, headers=admin_headers)).status_code == 422


# ---------- видимость и отмена ----------

@pytest.mark.auth
@pytest.mark.negative
async def test_users_see_only_their_own_requests(
    client, student_headers, other_student_headers, admin_headers, vice_rector_headers, student_id
):
    mine = await create(client, student_headers)
    assert [r["id"] for r in (await client.get(URL, headers=student_headers)).json()] == [mine["id"]]
    assert (await client.get(URL, headers=other_student_headers)).json() == []
    assert (await client.get(f"{URL}/{mine['id']}", headers=other_student_headers)).status_code == 403
    assert (await client.get(f"{URL}/{mine['id']}/approvals", headers=other_student_headers)).status_code == 403
    assert (await client.get(URL, params={"user_id": student_id}, headers=other_student_headers)).status_code == 403
    assert len((await client.get(URL, headers=admin_headers)).json()) == 1
    assert len((await client.get(URL, headers=vice_rector_headers)).json()) == 1
    assert (await client.get(f"{URL}/9999", headers=admin_headers)).status_code == 404


async def test_filters_by_status_type_and_awaiting_me(client, two_step, student_headers, student_id, admin_headers, vice_rector_headers):
    software = await create(client, student_headers)
    purchase = await create(client, student_headers, request_type="new_equipment", title="Купить принтер")
    await decide(client, purchase["id"], admin_headers)
    assert [r["id"] for r in (await client.get(URL, params={"awaiting_me": "true"}, headers=admin_headers)).json()] == [software["id"]]
    assert [r["id"] for r in (await client.get(URL, params={"awaiting_me": "true"}, headers=vice_rector_headers)).json()] == [purchase["id"]]
    assert (await client.get(URL, params={"awaiting_me": "true"}, headers=student_headers)).status_code == 403
    by_type = await client.get(URL, params={"request_type": "software_install"}, headers=admin_headers)
    assert [r["id"] for r in by_type.json()] == [software["id"]]
    by_status = await client.get(URL, params={"status": "admin_approved"}, headers=admin_headers)
    assert [r["id"] for r in by_status.json()] == [purchase["id"]]
    assert (await client.get(URL, params={"status": "weird"}, headers=admin_headers)).status_code == 422
    assert (await client.get(URL, params={"limit": 1}, headers=admin_headers)).headers["X-Total-Count"] == "2"


async def test_owner_can_cancel_only_while_under_review(client, student_headers, other_student_headers, admin_headers):
    item = await create(client, student_headers)
    assert (await client.delete(f"{URL}/{item['id']}", headers=other_student_headers)).status_code == 403
    assert (await client.delete(f"{URL}/{item['id']}", headers=student_headers)).status_code == 204
    assert (await client.get(f"{URL}/{item['id']}", headers=student_headers)).json()["status"] == "cancelled"
    assert (await client.delete(f"{URL}/{item['id']}", headers=student_headers)).status_code == 409
    approved = await create(client, student_headers)
    await decide(client, approved["id"], admin_headers)
    assert (await client.delete(f"{URL}/{approved['id']}", headers=student_headers)).status_code == 409


async def test_approvals_history_endpoint(client, two_step, student_headers, admin_headers, vice_rector_headers):
    item = await create(client, student_headers, request_type="new_equipment")
    assert (await client.get(f"{URL}/{item['id']}/approvals", headers=student_headers)).json() == []
    await decide(client, item["id"], admin_headers, "approved", "Нужно")
    history = (await client.get(f"{URL}/{item['id']}/approvals", headers=student_headers)).json()
    assert len(history) == 1 and history[0]["comment"] == "Нужно" and history[0]["role"] == "admin"
