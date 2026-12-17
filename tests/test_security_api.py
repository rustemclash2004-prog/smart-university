"""Безопасность и сквозные свойства API: токены, защита от BOLA/IDOR, инъекции, формат ошибок, служебные ручки."""
import pytest

from app.database import get_db
from app.main import app
from tests.helpers import slot

pytestmark = [pytest.mark.integration, pytest.mark.api, pytest.mark.auth]


# ---------- режим «токен обязателен» ----------

@pytest.mark.negative
async def test_strict_mode_requires_token_everywhere_for_reservations(client, strict_auth, student_id, equipment_id, book):
    start, end = slot()
    assert (await book(student_id, equipment_id, start, end)).status_code == 401
    assert (await client.get("/api/v1/reservations")).status_code == 401
    assert (await client.get("/api/v1/notifications")).status_code == 401
    assert (await client.delete("/api/v1/reservations/1", params={"user_id": student_id})).status_code == 401


async def test_strict_mode_with_token_works_and_scopes_data(
    client, strict_auth, student_id, student_headers, other_student_headers, equipment_id, book
):
    start, end = slot()
    created = await book(None, equipment_id, start, end, headers=student_headers)
    assert created.status_code == 201 and created.json()["user_id"] == student_id
    mine = await client.get("/api/v1/reservations", headers=student_headers)
    assert len(mine.json()) == 1
    assert (await client.get("/api/v1/reservations", headers=other_student_headers)).json() == []


# ---------- защита от BOLA / IDOR (чужие объекты) ----------

@pytest.mark.negative
async def test_user_cannot_book_on_behalf_of_another_user(client, student_headers, other_student_id, equipment_id, book):
    start, end = slot()
    response = await book(other_student_id, equipment_id, start, end, headers=student_headers)
    assert response.status_code == 403 and response.json()["error"]["code"] == "FORBIDDEN"


async def test_admin_can_book_on_behalf_of_user(client, admin_headers, student_id, equipment_id, book):
    start, end = slot()
    response = await book(student_id, equipment_id, start, end, headers=admin_headers)
    assert response.status_code == 201 and response.json()["user_id"] == student_id


@pytest.mark.negative
async def test_user_cannot_access_foreign_reservation(
    client, student_id, other_student_id, student_headers, other_student_headers, admin_headers, equipment_id, book
):
    start, end = slot()
    reservation_id = (await book(student_id, equipment_id, start, end)).json()["id"]
    url = f"/api/v1/reservations/{reservation_id}"
    assert (await client.get(url, headers=other_student_headers)).status_code == 403
    assert (await client.delete(url, headers=other_student_headers)).status_code == 403
    new_start, new_end = slot(hour=15)
    assert (await client.patch(url, json={"start_time": new_start, "end_time": new_end}, headers=other_student_headers)).status_code == 403
    assert (await client.get(url, headers=student_headers)).status_code == 200
    assert (await client.get(url, headers=admin_headers)).status_code == 200


@pytest.mark.negative
async def test_user_cannot_list_foreign_reservations_or_notifications(
    client, student_id, other_student_id, student_headers, other_student_headers, equipment_id, book
):
    start, end = slot()
    await book(student_id, equipment_id, start, end)
    assert (await client.get("/api/v1/reservations", params={"user_id": student_id}, headers=other_student_headers)).status_code == 403
    assert (await client.get("/api/v1/notifications", params={"user_id": student_id}, headers=other_student_headers)).status_code == 403
    assert (await client.get("/api/v1/reservations", params={"user_id": student_id}, headers=student_headers)).status_code == 200


async def test_open_mode_allows_anonymous_reads(client, student_id, equipment_id, book):
    """Документируем известное ограничение открытого режима: без токена данные доступны по user_id."""
    start, end = slot()
    await book(student_id, equipment_id, start, end)
    assert len((await client.get("/api/v1/reservations", params={"user_id": student_id})).json()) == 1


# ---------- защита от инъекций ----------

@pytest.mark.negative
@pytest.mark.parametrize("payload", ["' OR '1'='1", "'; DROP TABLE equipment; --", "%' OR 1=1 --", "<script>alert(1)</script>"])
async def test_sql_injection_in_search_is_harmless(client, equipment_id, payload):
    response = await client.get("/api/v1/equipment", params={"q": payload})
    assert response.status_code == 200 and response.json() == []
    assert len((await client.get("/api/v1/equipment")).json()) == 1  # таблица цела


@pytest.mark.negative
async def test_sql_injection_in_login_and_registration(client):
    login = await client.post("/api/v1/auth/login", data={"username": "admin' OR '1'='1' --", "password": "x' OR '1'='1"})
    assert login.status_code == 401
    register = await client.post("/api/v1/users", json={"email": "a'; DROP TABLE users; --@x.kz", "password": "securepassword123"})
    assert register.status_code in (201, 422)
    assert (await client.post("/api/v1/auth/login", data={"username": "nobody@x.kz", "password": "securepassword123"})).status_code == 401


async def test_script_in_purpose_is_returned_as_plain_json_text(client, student_id, equipment_id, book):
    start, end = slot()
    response = await book(student_id, equipment_id, start, end, purpose="<script>alert(1)</script>")
    assert response.status_code == 201
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["purpose"] == "<script>alert(1)</script>"


# ---------- формат ошибок и служебные заголовки ----------

async def test_unknown_route_and_method_use_error_format(client):
    missing = await client.get("/api/v1/nothing-here")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_FOUND"
    wrong_method = await client.put("/api/v1/laboratories")
    assert wrong_method.status_code == 405 and wrong_method.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


async def test_responses_have_request_id_and_security_headers(client):
    response = await client.get("/health")
    assert response.headers["X-Request-ID"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    echoed = await client.get("/health", headers={"X-Request-ID": "trace-123"})
    assert echoed.headers["X-Request-ID"] == "trace-123"


async def test_no_user_response_exposes_password_hash(client, admin_headers, student_id):
    body = (await client.get("/api/v1/users", headers=admin_headers)).text
    assert "password" not in body and "$2b$" not in body


# ---------- служебные ручки и страницы ----------

async def test_health_ok_and_public_config(client):
    health = await client.get("/health")
    assert health.status_code == 200 and health.json()["database"] == "ok"
    config = (await client.get("/api/v1/config/public")).json()
    assert config["work_start"] == "08:00" and config["work_end"] == "20:00"
    assert config["utc_offset_hours"] == 0 and config["require_auth"] is False


async def test_health_returns_503_when_database_is_down(client):
    class BrokenSession:
        async def execute(self, *args, **kwargs):
            raise RuntimeError("db is down")

    async def broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db
    response = await client.get("/health")
    assert response.status_code == 503 and response.json()["status"] == "error"


async def test_web_interface_and_docs_are_served(client):
    home = await client.get("/")
    assert home.status_code == 200 and "text/html" in home.headers["content-type"]
    assert "Бронирование оборудования" in home.text
    docs = await client.get("/docs")
    assert docs.status_code == 200 and "SwaggerUIBundle" in docs.text


async def test_openapi_description_is_not_an_indented_code_block(client):
    """Регрессия: описание с отступом 4+ пробела Markdown показывает как «сырой» код."""
    description = (await client.get("/openapi.json")).json()["info"]["description"]
    assert description.strip()
    assert not any(line.startswith("    ") for line in description.splitlines())
