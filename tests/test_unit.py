"""Unit-тесты: чистая бизнес-логика, авторизация, ошибки, уведомления (без БД и HTTP)."""
import json
from datetime import date, datetime
from types import SimpleNamespace

import jwt
import pytest
from starlette.requests import Request

from app import auth
from app.exceptions import AppError, ConflictError, NotFoundError, unhandled_exception_handler
from app.services import (
    campus_day_window,
    compute_free_slots,
    intervals_overlap,
    overlap_hours,
    usage_summary,
    within_work_hours,
    workflow,
)
from app.services.notifications import NotificationDispatcher

pytestmark = pytest.mark.unit


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(2030, 1, 1, hour, minute)


# ---------- пересечение интервалов ----------

def test_intervals_overlap_detects_partial_overlap():
    assert intervals_overlap(dt(10), dt(12), dt(11), dt(13)) is True


def test_intervals_overlap_detects_containment():
    assert intervals_overlap(dt(10), dt(14), dt(11), dt(12)) is True


@pytest.mark.boundary
def test_adjacent_intervals_do_not_overlap():
    assert intervals_overlap(dt(10), dt(12), dt(12), dt(14)) is False


def test_separate_intervals_do_not_overlap():
    assert intervals_overlap(dt(8), dt(9), dt(15), dt(16)) is False


@pytest.mark.boundary
def test_overlap_by_one_minute_is_detected():
    assert intervals_overlap(dt(10), dt(12), dt(11, 59), dt(13)) is True


def test_overlap_hours_values():
    assert overlap_hours(dt(10), dt(12), dt(11), dt(14)) == 1.0
    assert overlap_hours(dt(10), dt(11), dt(12), dt(13)) == 0.0


# ---------- свободные слоты ----------

def test_free_slots_without_bookings_is_whole_window():
    assert compute_free_slots(dt(8), dt(20), []) == [(dt(8), dt(20))]


def test_free_slots_excludes_busy_intervals():
    busy = [(dt(10), dt(12)), (dt(14), dt(15))]
    assert compute_free_slots(dt(8), dt(20), busy) == [(dt(8), dt(10)), (dt(12), dt(14)), (dt(15), dt(20))]


def test_free_slots_clips_to_window_and_merges_overlaps():
    busy = [(dt(6), dt(9)), (dt(8), dt(11)), (dt(19), dt(23))]
    assert compute_free_slots(dt(8), dt(20), busy) == [(dt(11), dt(19))]


@pytest.mark.boundary
def test_free_slots_fully_busy_day_is_empty():
    assert compute_free_slots(dt(8), dt(20), [(dt(7), dt(21))]) == []


# ---------- время вуза ----------

def test_campus_day_window_applies_timezone_offset():
    start, end = campus_day_window(date(2030, 1, 10), 5)
    assert (start, end) == (datetime(2030, 1, 10, 3), datetime(2030, 1, 10, 15))


@pytest.mark.boundary
def test_within_work_hours_boundaries():
    assert within_work_hours(dt(8), dt(20), 0) is True
    assert within_work_hours(dt(7, 59), dt(9), 0) is False
    assert within_work_hours(dt(19), dt(20, 1), 0) is False


def test_within_work_hours_respects_offset_and_day_change():
    assert within_work_hours(datetime(2030, 1, 10, 5), datetime(2030, 1, 10, 7), 5) is True  # 10:00-12:00 местного
    assert within_work_hours(datetime(2030, 1, 10, 14), datetime(2030, 1, 10, 16), 5) is False  # до 21:00 местного
    assert within_work_hours(dt(19), datetime(2030, 1, 2, 1), 0) is False  # переход через полночь


# ---------- статистика ----------

def test_usage_summary_computes_utilization():
    result = usage_summary({1: "Микроскоп", 2: "Принтер"}, [(1, dt(10), dt(12)), (1, dt(14), dt(16))], dt(0), datetime(2030, 1, 2), 12)
    first = result[0]
    assert first["reservations_count"] == 2 and first["booked_hours"] == 4.0
    assert first["available_hours"] == 12.0 and first["utilization_percent"] == 33.3
    assert result[1]["reservations_count"] == 0 and result[1]["utilization_percent"] == 0.0


def test_usage_summary_caps_utilization_at_100():
    result = usage_summary({1: "A"}, [(1, dt(0), datetime(2030, 1, 2))], dt(0), datetime(2030, 1, 2), 12)
    assert result[0]["utilization_percent"] == 100.0 and result[0]["idle_hours"] == 0.0


# ---------- пароли и токены ----------

def test_password_hash_is_not_plaintext_and_verifies():
    hashed = auth.hash_password("secret-pass-1")
    assert hashed != "secret-pass-1"
    assert auth.verify_password("secret-pass-1", hashed) is True
    assert auth.verify_password("wrong-pass", hashed) is False


def test_verify_password_with_plaintext_in_db_returns_false():
    assert auth.verify_password("anything", "not-a-bcrypt-hash") is False


def test_same_password_gives_different_hashes():
    assert auth.hash_password("same-password") != auth.hash_password("same-password")


@pytest.mark.auth
def test_access_token_roundtrip():
    payload = auth.decode_token(auth.create_access_token(5, "teacher"))
    assert payload["sub"] == "5" and payload["role"] == "teacher"


@pytest.mark.auth
def test_expired_token_is_rejected():
    with pytest.raises(jwt.ExpiredSignatureError):
        auth.decode_token(auth.create_access_token(5, "student", expires_minutes=-1))


@pytest.mark.auth
def test_token_signed_with_other_key_is_rejected():
    forged = jwt.encode({"sub": "1", "role": "admin"}, "another-secret-key-0123456789012345", algorithm="HS256")
    with pytest.raises(jwt.InvalidSignatureError):
        auth.decode_token(forged)


# ---------- исключения и обработчики ----------

def test_app_error_hierarchy_carries_status_and_code():
    assert NotFoundError("Бронь", 5).status_code == 404
    assert NotFoundError("Бронь", 5).details == {"resource": "Бронь", "id": 5}
    assert ConflictError("занято").status_code == 409
    assert isinstance(ConflictError("x"), AppError)


async def test_unhandled_exception_handler_returns_safe_500():
    request = Request({"type": "http", "method": "GET", "path": "/boom", "headers": [], "query_string": b""})
    response = await unhandled_exception_handler(request, RuntimeError("секрет внутри"))
    body = json.loads(response.body)
    assert response.status_code == 500
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "секрет" not in response.body.decode()  # детали ошибки не раскрываются клиенту


# ---------- уведомления (паттерн Strategy, mock/stub каналов) ----------

class _FakeChannel:
    name = "fake"

    def __init__(self):
        self.calls = []

    async def send(self, db, user, message):
        self.calls.append((user.id, message))


class _BrokenChannel:
    name = "broken"

    async def send(self, db, user, message):
        raise RuntimeError("шлюз недоступен")


async def test_dispatcher_sends_to_all_channels():
    first, second = _FakeChannel(), _FakeChannel()
    await NotificationDispatcher([first, second]).notify(None, SimpleNamespace(id=7), "привет")
    assert first.calls == second.calls == [(7, "привет")]


async def test_dispatcher_survives_failing_channel():
    ok = _FakeChannel()
    await NotificationDispatcher([_BrokenChannel(), ok]).notify(None, SimpleNamespace(id=1), "важно")
    assert ok.calls == [(1, "важно")]


# ---------- согласование: чистая логика ----------

TWO = ("admin", "vice_rector")
ONE = ("admin",)


def test_effective_chain_removes_vice_rector_when_disabled():
    assert workflow.effective_chain(TWO, True) == TWO
    assert workflow.effective_chain(TWO, False) == ONE
    assert workflow.effective_chain(ONE, True) == ONE


def test_expected_role_follows_stage():
    assert workflow.expected_role(TWO, "pending") == "admin"
    assert workflow.expected_role(TWO, "admin_approved") == "vice_rector"
    assert workflow.expected_role(TWO, "approved") is None
    assert workflow.expected_role(TWO, "rejected") is None


def test_status_after_approval_for_one_and_two_steps():
    assert workflow.status_after_approval(TWO, "pending") == "admin_approved"
    assert workflow.status_after_approval(TWO, "admin_approved") == "approved"
    assert workflow.status_after_approval(ONE, "pending") == "approved"
    with pytest.raises(ValueError):
        workflow.status_after_approval(TWO, "approved")


@pytest.mark.boundary
def test_leftover_second_stage_is_handled_by_admin_when_chain_shrinks():
    assert workflow.expected_role(ONE, "admin_approved") == "admin"
    assert workflow.status_after_approval(ONE, "admin_approved") == "approved"


def test_statuses_awaiting_by_role():
    assert workflow.statuses_awaiting("admin", True) == ["pending"]
    assert workflow.statuses_awaiting("vice_rector", True) == ["admin_approved"]
    assert workflow.statuses_awaiting("admin", False) == ["pending", "admin_approved"]
    assert workflow.statuses_awaiting("vice_rector", False) == []
    assert workflow.statuses_awaiting("student", True) == []


def test_request_types_have_expected_chains():
    assert workflow.REQUEST_TYPES["software_install"][1] == ONE
    assert workflow.REQUEST_TYPES["new_equipment"][1] == TWO
