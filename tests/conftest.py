import os

# Тесты всегда работают с изолированной БД в памяти и тестовыми настройками
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["CAMPUS_UTC_OFFSET_HOURS"] = "0"
os.environ["REQUIRE_AUTH_FOR_RESERVATIONS"] = "false"
os.environ["REQUIRE_VICE_RECTOR_APPROVAL"] = "false"  # по умолчанию в тестах один шаг; двухшаговый режим включает фикстура two_step
for _name in ("ADMIN_EMAIL", "ADMIN_PASSWORD", "DEMO_MODE"):
    os.environ.pop(_name, None)

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import models  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.bootstrap import ensure_reference_data  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "password123"


@pytest_asyncio.fixture
async def session_factory():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        await ensure_reference_data(session)
    yield factory
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session_factory):
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
def strict_auth(monkeypatch):
    """Включает режим «бронирование только с токеном»."""
    monkeypatch.setattr(settings, "require_auth_for_reservations", True)


@pytest.fixture
def two_step(monkeypatch):
    """Включает двухшаговое согласование: администратор, затем проректор."""
    monkeypatch.setattr(settings, "require_vice_rector_approval", True)


async def create_user(session_factory, email: str, role: str) -> int:
    async with session_factory() as session:
        user = models.User(email=email, password_hash=hash_password(PASSWORD), role=role)
        session.add(user)
        await session.commit()
        return user.id


async def auth_headers(client, email: str) -> dict:
    response = await client.post("/api/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest_asyncio.fixture
async def admin_id(session_factory):
    return await create_user(session_factory, "admin@university.edu", "admin")


@pytest_asyncio.fixture
async def student_id(session_factory):
    return await create_user(session_factory, "student@university.edu", "student")


@pytest_asyncio.fixture
async def other_student_id(session_factory):
    return await create_user(session_factory, "student2@university.edu", "student")


@pytest_asyncio.fixture
async def teacher_id(session_factory):
    return await create_user(session_factory, "teacher@university.edu", "teacher")


@pytest_asyncio.fixture
async def vice_rector_id(session_factory):
    return await create_user(session_factory, "prorector@university.edu", "vice_rector")


@pytest_asyncio.fixture
async def vice_rector_headers(client, vice_rector_id):
    return await auth_headers(client, "prorector@university.edu")


@pytest_asyncio.fixture
async def admin_headers(client, admin_id):
    return await auth_headers(client, "admin@university.edu")


@pytest_asyncio.fixture
async def student_headers(client, student_id):
    return await auth_headers(client, "student@university.edu")


@pytest_asyncio.fixture
async def other_student_headers(client, other_student_id):
    return await auth_headers(client, "student2@university.edu")


@pytest_asyncio.fixture
async def teacher_headers(client, teacher_id):
    return await auth_headers(client, "teacher@university.edu")


@pytest_asyncio.fixture
async def lab_id(client, admin_headers):
    response = await client.post(
        "/api/v1/laboratories", json={"name": "Физика", "room_number": "302"}, headers=admin_headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest_asyncio.fixture
async def equipment_id(client, admin_headers, lab_id):
    response = await client.post(
        "/api/v1/equipment",
        json={"name": "Микроскоп", "description": "Электронный", "lab_id": lab_id},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest_asyncio.fixture
async def book(client):
    """Создание брони: book(user_id, equipment_id, start, end, headers=None)."""

    async def _book(user_id, equipment_id, start, end, headers=None, purpose=None):
        payload = {"equipment_id": equipment_id, "start_time": start, "end_time": end}
        if user_id is not None:
            payload["user_id"] = user_id
        if purpose:
            payload["purpose"] = purpose
        return await client.post("/api/v1/reservations", json=payload, headers=headers)

    return _book
