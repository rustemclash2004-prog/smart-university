"""Переключение языка: словарь казахского перевода и его согласованность с сообщениями сервера."""
import ast
import json
import re
from pathlib import Path

import pytest

from tests.helpers import slot

pytestmark = [pytest.mark.i18n, pytest.mark.integration]

ROOT = Path(__file__).resolve().parent.parent
DICT = json.loads((ROOT / "app" / "static" / "i18n" / "kk.json").read_text(encoding="utf-8"))
PLACEHOLDER = re.compile(r"\{(\d+)\}")
CYRILLIC = re.compile("[А-Яа-яЁё]")
ERROR_CALLS = {"NotFoundError", "ConflictError", "BusinessRuleError", "UnprocessableError", "ForbiddenError", "UnauthorizedError", "error_body", "__init__"}


def _template(node):
    """Текст сообщения; у f-строк выражения заменяются на {0}, {1}, ... по порядку."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        text, index = "", 0
        for part in node.values:
            if isinstance(part, ast.Constant):
                text += part.value
            else:
                text += "{%d}" % index
                index += 1
        return text
    return None


def _server_messages():
    found = set()
    for path in (ROOT / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if name in ERROR_CALLS:
                for arg in list(node.args) + [kw.value for kw in node.keywords]:
                    text = _template(arg)
                    if text and CYRILLIC.search(text):
                        found.add(text)
    return found


def _regex(key):
    return re.compile("^" + re.sub(r"\\\{\d+\\\}", "(.+?)", re.escape(key)) + "$", re.S)


PATTERNS = sorted((k for k in DICT if PLACEHOLDER.search(k)), key=len, reverse=True)


def covered(message):
    """Переведётся ли сообщение интерфейсом (точное совпадение или шаблон с подстановками)."""
    return message in DICT or any(_regex(key).match(message) for key in PATTERNS)


async def test_dictionary_endpoint_serves_kazakh(client):
    response = await client.get("/i18n/kk.json")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == DICT


@pytest.mark.negative
async def test_unsupported_language_returns_404(client):
    response = await client.get("/i18n/de.json")
    assert response.status_code == 404 and response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_dictionary_entries_are_well_formed():
    assert len(DICT) > 300
    for key, value in DICT.items():
        assert CYRILLIC.search(key), f"ключ без кириллицы: {key!r}"
        assert isinstance(value, str) and value.strip(), f"пустой перевод: {key!r}"
        assert set(PLACEHOLDER.findall(key)) == set(PLACEHOLDER.findall(value)), f"не совпадают подстановки: {key!r}"


def test_every_server_error_message_has_a_translation():
    messages = _server_messages()
    assert len(messages) > 30  # проверка действительно нашла сообщения
    missing = sorted(m for m in messages if m not in DICT)
    assert missing == [], f"добавьте в app/static/i18n/kk.json: {missing}"


@pytest.mark.regression
async def test_server_notifications_are_covered_by_the_dictionary(
    client, two_step, student_id, student_headers, admin_headers, vice_rector_headers, equipment_id, book
):
    """Все виды уведомлений, которые создаёт сервер, должны переводиться (по шаблонам словаря)."""

    async def patch(path, headers, **body):
        response = await client.patch(path, json=body, headers=headers)
        assert response.status_code == 200, response.text

    async def new_request(kind, title):
        response = await client.post(
            "/api/v1/requests",
            json={"request_type": kind, "title": title, "description": "Подробное описание", "priority": "normal"},
            headers=student_headers,
        )
        assert response.status_code == 201, response.text
        return f"/api/v1/requests/{response.json()['id']}"

    ids = []
    for hour in (9, 12, 15):
        start, end = slot(hour=hour)
        ids.append((await book(student_id, equipment_id, start, end)).json()["id"])
    status_url = [f"/api/v1/reservations/{i}/status" for i in ids]
    await patch(status_url[0], admin_headers, status="approved")
    await patch(status_url[0], vice_rector_headers, status="approved")
    await patch(status_url[1], admin_headers, status="approved")
    await patch(status_url[1], vice_rector_headers, status="rejected", comment="Бюджет исчерпан")
    await patch(status_url[2], admin_headers, status="rejected")

    software = await new_request("software_install", "Установить MATLAB")
    await patch(f"{software}/decision", admin_headers, status="approved")
    await patch(f"{software}/progress", admin_headers, status="in_progress")
    await patch(f"{software}/progress", admin_headers, status="done", resolution="Установлено на ПК №4")
    repair = await new_request("repair", "Починить осциллограф")
    await patch(f"{repair}/decision", admin_headers, status="approved")
    await patch(f"{repair}/progress", admin_headers, status="done")
    purchase = await new_request("new_equipment", "Купить микроскоп")
    await patch(f"{purchase}/decision", admin_headers, status="approved")
    await patch(f"{purchase}/decision", vice_rector_headers, status="rejected", comment="Нет бюджета")
    printer = await new_request("new_equipment", "Купить принтер")
    await patch(f"{printer}/decision", admin_headers, status="approved")
    await patch(f"{printer}/decision", vice_rector_headers, status="approved")
    access = await new_request("access", "Доступ к серверу")
    await patch(f"{access}/decision", admin_headers, status="rejected")

    messages = [n["message"] for n in (await client.get("/api/v1/notifications", headers=admin_headers)).json()]
    assert len(messages) >= 20
    uncovered = [m for m in messages if not covered(m)]
    assert uncovered == [], f"нет шаблона перевода для: {uncovered}"


def test_ui_contains_language_switcher_and_dictionary_loader():
    html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    for marker in ("data-lang", "/i18n/kk.json", "su_lang", "const LANGS"):
        assert marker in html, marker
