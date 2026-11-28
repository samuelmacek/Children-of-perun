from email.message import Message
from io import BytesIO
import json

import pytest

from web.server import Handler


@pytest.fixture
def request_api(tmp_path, monkeypatch):
    monkeypatch.setenv("DRHOUSE_TICKETING_DB", str(tmp_path / "ticketing.db"))

    def request(method, path, body=None, *, role="supervisor", project="demo", key=None, user="demo",
                content_length=None, expect_json=True):
        handler = Handler.__new__(Handler)
        handler.command = method
        handler.path = path
        handler.requestline = f"{method} {path} HTTP/1.1"
        handler.request_version = "HTTP/1.1"
        handler.log_message = lambda *args: None
        handler.headers = Message()
        for name, value in (("x-user", user), ("x-role", role), ("x-project", project), ("Idempotency-Key", key)):
            if value is not None:
                handler.headers[name] = value
        if isinstance(body, bytes):
            payload = body
        else:
            payload = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
        handler.headers["Content-Length"] = str(len(payload) if content_length is None else content_length)
        handler.rfile = BytesIO(payload)
        handler.wfile = BytesIO()
        getattr(handler, f"do_{method}")()
        headers, response = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
        status = int(headers.split(b" ", 2)[1])
        assert f"Content-Length: {len(response)}".encode() in headers
        if not expect_json:
            return status, response
        assert b"Content-Type: application/json; charset=utf-8" in headers
        return status, json.loads(response)

    return request


def test_slovak_outage_scenario_through_http_handlers(request_api):
    def call(method, path, body=None, *, status=200, **kwargs):
        actual, result = request_api(method, path, body, **kwargs)
        assert actual == status, result
        return result

    tickets = [
        call("POST", "/api/tickets", {"title": f"Výpadok internetu · Bratislava · {site}"},
             status=201, role="operator") for site in ("byt A", "byt B")
    ]
    ids = [entry["id"] for entry in tickets]
    title = "Vymeniť chybný zdroj v rozvádzači"
    repair = call("POST", "/api/tasks", {"kind": "REPAIR", "title": title}, status=201, role="operator")
    task_id = repair["id"]
    task_path = f"/api/tasks/{task_id}"
    for ticket_id in ids:
        call("POST", "/api/links", {"ticket_id": ticket_id, "task_id": task_id, "role": "REQUIRED_REPAIR"},
             status=201)
    task = call("GET", task_path, role="viewer")
    assert task["title"] == title
    assert task["preview"]["would_close"] == ids
    note = "Napájanie stabilné a pripojenie obnovené"
    payload = {"verification_note": note, "expected_version": repair["version"]}
    original = call("POST", f"{task_path}/confirm", payload, key="outage-1")
    assert original["closed"] == ids
    for ticket_id in ids:
        entry = call("GET", f"/api/tickets/{ticket_id}", role="viewer")
        assert entry["status"] == "CLOSED" and entry["close_reason"] == note
        assert entry["links"][0]["confirmation"]["verification_note"] == note
        history = call("GET", f"/api/audit?entity=ticket&id={ticket_id}", role="viewer")
        closed, = [row for row in history if row["action"] == "TICKET_CLOSED"]
        assert closed["origin"] == "SYSTEM" and closed["operation_id"] == original["operation_id"]

    reopen_reason = "Zákazník stále hlási výpadok"
    a, b = (f"/api/tickets/{ticket_id}" for ticket_id in ids)
    reopened = call("POST", f"{a}/reopen", {"reason": reopen_reason})
    assert reopened["status"] == "OPEN" and reopened["auto_close_enabled"] is False
    assert all(reopened[field] is None for field in (
        "closed_at", "close_origin", "close_reason", "closed_by_task_id", "closed_by_confirmation_id"
    ))
    assert call("GET", b)["status"] == "CLOSED"
    assert call("GET", task_path)["confirmation"]["id"] == original["confirmation"]["id"]
    assert call("GET", a)["why_still_open"]["reason_code"] == "AUTO_CLOSE_DISABLED"
    assert call("POST", f"{task_path}/confirm", payload, key="outage-1") == original
    assert call("POST", f"{a}/auto-close")["status"] == "OPEN"
    assert call("POST", f"{task_path}/confirm", payload, key="outage-1") == original
    assert call("GET", a)["status"] == "OPEN"
    reopened_task = call("POST", f"{task_path}/reopen")
    assert reopened_task["current_confirmation_id"] is None
    call("POST", f"{task_path}/confirm", payload, key="stale", status=409)
    second = call("POST", f"{task_path}/confirm", dict(payload, expected_version=reopened_task["version"]),
                  key="outage-2")
    assert second["closed"] == [ids[0]]
    assert second["skipped"][0]["reason_code"] == "TERMINAL_STATE"
    assert call("GET", b)["closed_by_confirmation_id"] == original["confirmation"]["id"]
    history = call("GET", f"/api/audit?entity=ticket&id={ids[0]}")
    reopen_event = next(row for row in history if row["action"] == "TICKET_REOPENED")
    assert reopen_event["reason"] == reopen_reason
    assert reopen_event["data"]["previous_close"]["closed_by_confirmation_id"] == original["confirmation"]["id"]

    extra = call("POST", "/api/tickets", {"title": "Výpadok internetu · Bratislava · byt C"}, status=201)
    new_ticket_id = extra["id"]
    second_repair = call("POST", "/api/tasks", {"kind": "REPAIR", "title": "Opraviť optickú prípojku"}, status=201)
    for required_id in (task_id, second_repair["id"]):
        call("POST", "/api/links", {"ticket_id": new_ticket_id, "task_id": required_id, "role": "REQUIRED_REPAIR"},
             status=201)
    third = call("POST", f"{task_path}/confirm", dict(payload, expected_version=second["task_version"]),
                 key="outage-3")
    assert third["closed"] == []
    waiting = call("GET", f"/api/tickets/{new_ticket_id}")
    assert waiting["status"] == "OPEN"
    assert waiting["why_still_open"]["pending_task_ids"] == [second_repair["id"]]
    final = call("POST", f"/api/tasks/{second_repair['id']}/confirm",
                 dict(payload, expected_version=second_repair["version"]), key="outage-4")
    assert final["closed"] == [new_ticket_id]


def test_crud_link_changes_manual_close_and_status(request_api):
    status, ticket = request_api("POST", "/api/tickets", {"title": "Outage", "description": "No signal"})
    assert status == 201
    status, task = request_api("POST", "/api/tasks", {"kind": "DIAGNOSTIC", "title": "Check signal"})
    assert status == 201
    ticket_id, task_id = ticket["id"], task["id"]
    ticket_path, task_path = f"/api/tickets/{ticket_id}", f"/api/tasks/{task_id}"
    assert request_api("GET", "/api/tickets", role="viewer") == (200, [ticket])
    assert request_api("GET", "/api/tasks", role="viewer") == (200, [task])
    status, changed = request_api("PATCH", ticket_path, {"status": "PENDING_APPROVAL", "expected_version": 1},
                                  role="operator")
    assert status == 200 and changed["version"] == 2
    status, changed = request_api("PATCH", task_path, {"title": "Measure signal"}, role="operator")
    assert status == 200 and changed["title"] == "Measure signal"
    link = {"ticket_id": ticket_id, "task_id": task_id}
    assert request_api("POST", "/api/links", link, role="operator")[1]["role"] == "RELATED"
    assert request_api("PATCH", "/api/links", dict(link, role="REQUIRED_REPAIR"))[0] == 400
    status, changed = request_api("POST", f"{task_path}/status", {"status": "DONE", "outcome": "Measured"},
                                  role="operator")
    assert status == 200 and changed["outcome"] == "Measured" and changed["current_confirmation_id"] is None
    assert request_api("DELETE", "/api/links", link, role="operator") == (200, dict(link, deleted=True))
    status, closed = request_api("POST", f"{ticket_path}/close", {"reason": "Manually approved"})
    assert status == 200 and closed["close_origin"] == "MANUAL"
    status, rows = request_api("GET", f"/api/audit?entity=ticket&id={ticket_id}")
    assert status == 200 and [row["action"] for row in rows] == ["LINKED", "UNLINKED", "TICKET_CLOSED"]
    status, task = request_api("POST", "/api/tasks", {"kind": "REPAIR", "title": "Repair"})
    assert status == 201
    link = dict(link, task_id=task["id"])
    assert request_api("POST", "/api/links", link)[0] == 201
    assert request_api("PATCH", "/api/links", dict(link, role="REQUIRED_REPAIR"))[1]["role"] == "REQUIRED_REPAIR"
    assert request_api("PATCH", "/api/links", dict(link, role="RELATED"), role="operator")[1]["role"] == "RELATED"


def test_json_failures_role_project_scope_and_idempotency(request_api):
    status, task = request_api("POST", "/api/tasks", {"kind": "REPAIR", "title": "Repair"}, role="operator")
    assert status == 201
    path = f"/api/tasks/{task['id']}"
    verify = f"{path}/confirm"
    payload = {"expected_version": 1, "verification_note": "Restored"}
    for status, code, method, url, body, headers in (
        (400, "INVALID_REQUEST", "POST", "/api/tickets", b"{", {}),
        (400, "INVALID_REQUEST", "POST", "/api/tickets", b"null", {}),
        (400, "INVALID_REQUEST", "POST", "/api/tickets", {"title": "Outage", "project_id": "other"}, {}),
        (400, "INVALID_REQUEST", "POST", verify, payload, {}),
        (400, "INVALID_REQUEST", "POST", verify, dict(payload, expected_version=True), {"key": "abc"}),
        (400, "INVALID_REQUEST", "GET", "/api/tasks/one", None, {}),
        (400, "INVALID_REQUEST", "GET", "/api/audit?entity=task&id=1&id=2", None, {}),
        (400, "INVALID_ACTOR", "GET", "/api/tasks", None, {"project": None}),
        (403, "FORBIDDEN", "GET", path, None, {"role": "administrator"}),
        (403, "FORBIDDEN", "POST", verify, payload, {"role": "operator", "key": "abc"}),
        (404, "NOT_FOUND", "GET", path, None, {"project": "other"}),
        (404, "NOT_FOUND", "POST", verify, payload, {"project": "other", "key": "abc"}),
        (404, "NOT_FOUND", "GET", f"{path}/unknown", None, {}),
    ):
        actual, failure = request_api(method, url, body, **headers)
        assert actual == status
        assert failure["error"]["code"] == code and failure["error"]["message"]
    result = request_api("POST", verify, payload, key="abc")
    assert result[0] == 200
    assert request_api("POST", verify, payload, key="abc") == result
    assert request_api("POST", verify, dict(payload, verification_note="Different"), key="abc")[0] == 422
    assert request_api("POST", verify, payload, key="new-key")[0] == 409
    assert request_api("GET", "/api/tasks", role="viewer", project="other") == (200, [])


def test_short_json_body_is_rejected_without_creating_a_ticket(request_api):
    payload = b'{"title":"Outage"}'
    status, result = request_api("POST", "/api/tickets", payload, content_length=len(payload) + 1)
    assert status == 400 and result["error"]["code"] == "INVALID_REQUEST"
    assert request_api("GET", "/api/tickets") == (200, [])


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "DELETE"])
def test_malformed_request_target_sends_bad_request(request_api, method):
    status, body = request_api(method, "http://[::1/api/tickets", expect_json=False)
    assert status == 400 and b"Invalid request" in body
