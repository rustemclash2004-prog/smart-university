"""Регистрация, вход, роли, профиль (интеграционные API-тесты)."""
import jwt
import pytest

from app.config import settings

pytestmark = [pytest.mark.integration, pytest.mark.api]

REGISTER = {"email": "new.student@university.edu", "password": "securepassword123", "role": "student"}


async def test_register_success_and_password_not_exposed(client):
    response = await client.post("/api/v1/users", json={**REGISTER, "email": "New.Student@University.edu"})
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "new.student@university.edu"  # email нормализуется
    assert data["role"] == "student" and "id" in data
    assert "password" not in data and "password_hash" not in data


@pytest.mark.negative
async def test_register_duplicate_email_returns_409(client):
    assert (await client.post("/api/v1/users", json=REGISTER)).status_code == 201
    response = await client.post("/api/v1/users", json=REGISTER)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


@pytest.mark.negative
@pytest.mark.auth
async def test_register_as_admin_is_rejected(client):
    response = await client.post("/api/v1/users", json={**REGISTER, "role": "admin"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.negative
@pytest.mark.parametrize("email", ["plain", "a@b", "@university.edu", "a b@university.edu"])
async def test_register_invalid_email_returns_422(client, email):
    assert (await client.post("/api/v1/users", json={**REGISTER, "email": email})).status_code == 422


@pytest.mark.boundary
@pytest.mark.parametrize(("length", "expected"), [(7, 422), (8, 201), (72, 201), (73, 422)])
async def test_register_password_length_boundaries(client, length, expected):
    response = await client.post("/api/v1/users", json={**REGISTER, "password": "x" * length})
    assert response.status_code == expected


@pytest.mark.auth
async def test_login_success_returns_bearer_token(client):
    await client.post("/api/v1/users", json=REGISTER)
    response = await client.post(
        "/api/v1/auth/login", data={"username": REGISTER["email"], "password": REGISTER["password"]}
    )
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer" and response.json()["access_token"]


@pytest.mark.negative
@pytest.mark.auth
@pytest.mark.parametrize("username", ["new.student@university.edu", "nobody@university.edu"])
async def test_login_wrong_credentials_returns_401(client, username):
    await client.post("/api/v1/users", json=REGISTER)
    response = await client.post("/api/v1/auth/login", data={"username": username, "password": "badpassword999"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.auth
async def test_me_returns_current_user(client, student_headers):
    response = await client.get("/api/v1/users/me", headers=student_headers)
    assert response.status_code == 200 and response.json()["email"] == "student@university.edu"


@pytest.mark.auth
@pytest.mark.negative
async def test_missing_invalid_and_tampered_tokens_return_401(client, student_headers):
    assert (await client.get("/api/v1/users/me")).status_code == 401
    assert (await client.get("/api/v1/users/me", headers={"Authorization": "Bearer not.a.token"})).status_code == 401
    token = student_headers["Authorization"].split()[1]
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    assert (await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {tampered}"})).status_code == 401


@pytest.mark.auth
@pytest.mark.negative
async def test_expired_token_returns_401(client, student_id):
    expired = jwt.encode(
        {"sub": str(student_id), "role": "student", "exp": 1}, settings.secret_key, algorithm="HS256"
    )
    response = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


@pytest.mark.auth
@pytest.mark.negative
async def test_token_of_unknown_user_returns_401(client):
    token = jwt.encode({"sub": "99999", "role": "admin", "exp": 4102444800}, settings.secret_key, algorithm="HS256")
    assert (await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401


@pytest.mark.auth
async def test_roles_student_cannot_list_users_admin_can(client, student_headers, admin_headers):
    assert (await client.get("/api/v1/users")).status_code == 401
    assert (await client.get("/api/v1/users", headers=student_headers)).status_code == 403
    response = await client.get("/api/v1/users", headers=admin_headers)
    assert response.status_code == 200 and len(response.json()) == 2


@pytest.mark.auth
async def test_admin_changes_role_and_student_cannot(client, admin_headers, student_headers, student_id):
    forbidden = await client.patch(f"/api/v1/users/{student_id}/role", json={"role": "admin"}, headers=student_headers)
    assert forbidden.status_code == 403
    ok = await client.patch(f"/api/v1/users/{student_id}/role", json={"role": "teacher"}, headers=admin_headers)
    assert ok.status_code == 200 and ok.json()["role"] == "teacher"
    assert (await client.patch("/api/v1/users/9999/role", json={"role": "teacher"}, headers=admin_headers)).status_code == 404


async def test_users_pagination_sets_total_count_header(client, admin_headers, student_id, teacher_id):
    response = await client.get("/api/v1/users", params={"limit": 1, "offset": 1}, headers=admin_headers)
    assert response.status_code == 200 and len(response.json()) == 1
    assert response.headers["X-Total-Count"] == "3"


@pytest.mark.negative
@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
async def test_pagination_boundaries_are_validated(client, admin_headers, params):
    assert (await client.get("/api/v1/users", params=params, headers=admin_headers)).status_code == 422


async def test_profile_one_to_one_flow(client, student_headers):
    assert (await client.get("/api/v1/users/me/profile", headers=student_headers)).status_code == 404
    created = await client.put(
        "/api/v1/users/me/profile", json={"full_name": "Иван Иванов", "department": "Физика"}, headers=student_headers
    )
    assert created.status_code == 200
    updated = await client.put(
        "/api/v1/users/me/profile", json={"full_name": "Иван Петров", "phone": "+77001234567"}, headers=student_headers
    )
    assert updated.json()["id"] == created.json()["id"]  # запись одна (1:1)
    fetched = await client.get("/api/v1/users/me/profile", headers=student_headers)
    assert fetched.json()["full_name"] == "Иван Петров" and fetched.json()["department"] is None
