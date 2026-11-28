"""JSON endpoints for the local hackathon server.

X-User, X-Role and X-Project stand in for verified identity and membership.
The local demo can supply these headers directly. A shared deployment needs
an authentication layer that sets these values from a trusted identity.
"""

from contextlib import closing
import json
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

from drhouse.ticketing import db, service
from drhouse.ticketing.models import Actor, TicketingError


# Specs are (handler, required fields, optional fields, success status).
COLLECTIONS = {
    ("GET", "/api/tickets"): (service.list_tickets, (), (), 200),
    ("GET", "/api/tasks"): (service.list_tasks, (), (), 200),
    ("POST", "/api/tickets"): (service.create_ticket, ("title",), ("description", "status"), 201),
    ("POST", "/api/tasks"): (service.create_task, ("kind", "title"), ("status", "outcome"), 201),
    ("POST", "/api/links"): (service.link_task, ("ticket_id", "task_id"), ("role",), 201),
    ("PATCH", "/api/links"): (service.change_link_role, ("ticket_id", "task_id", "role"), (), 200),
    ("DELETE", "/api/links"): (service.unlink_task, ("ticket_id", "task_id"), (), 200),
}

RECORDS = {
    ("GET", "tickets", None): (service.get_ticket, (), (), 200),
    ("GET", "tasks", None): (service.get_task, (), (), 200),
    ("PATCH", "tickets", None): (
        service.update_ticket, (), ("title", "description", "status", "expected_version"), 200,
    ),
    ("PATCH", "tasks", None): (
        service.update_task, (), ("kind", "title", "status", "outcome", "expected_version"), 200,
    ),
    ("POST", "tickets", "reopen"): (service.reopen_ticket, ("reason",), ("expected_version",), 200),
    ("POST", "tickets", "close"): (service.close_ticket, ("reason",), ("expected_version",), 200),
    ("POST", "tickets", "auto-close"): (service.enable_auto_close, (), ("reason", "expected_version"), 200),
    ("POST", "tasks", "reopen"): (service.reopen_task, (), ("reason", "expected_version"), 200),
    ("POST", "tasks", "status"): (service.set_task_status, ("status",), ("outcome", "expected_version"), 200),
    ("POST", "tasks", "confirm"): (service.confirm_repair, ("expected_version", "verification_note"), (), 200),
}


def is_ticketing_path(path):
    return re.match(r"^/api/(?:tickets|tasks|links|audit)(?:/|$)", path) is not None


def _invalid(message):
    raise TicketingError(400, "INVALID_REQUEST", message)


def _path_id(value):
    if not re.fullmatch(r"[0-9]{1,19}", value):
        _invalid("An ID must be a positive integer.")
    return int(value)


def _fields(body, required, optional):
    if not isinstance(body, dict):
        _invalid("The request body must be a JSON object.")
    missing = set(required) - body.keys()
    if missing:
        _invalid(f"Missing fields: {', '.join(sorted(missing))}.")
    extra = body.keys() - set(required) - set(optional)
    if extra:
        _invalid("The request contains unsupported fields.")
    return body.copy()


def dispatch(conn, method, target, headers, body=None):
    """Dispatch decoded JSON to the service and return (status, response body)."""
    headers = {key.lower(): value for key, value in headers.items()}
    actor = Actor(headers.get("x-user"), headers.get("x-role"), headers.get("x-project"))
    url = urlsplit(target)
    args = ()
    spec = COLLECTIONS.get((method, url.path))
    if method == "GET" and url.path == "/api/audit":
        query = parse_qs(url.query, keep_blank_values=True)
        if set(query) != {"entity", "id"} or any(len(values) != 1 for values in query.values()):
            _invalid("Supply an entity and an ID.")
        return 200, service.list_audit(conn, actor, query["entity"][0], _path_id(query["id"][0]))
    if spec is None:
        match = re.fullmatch(r"/api/(tickets|tasks)/([^/]+)(?:/([^/]+))?", url.path)
        if match:
            entity, record_id, action = match.groups()
            spec = RECORDS.get((method, entity, action))
            if spec is not None:
                args = (_path_id(record_id),)
    if spec is None:
        raise TicketingError(404, "NOT_FOUND", "Ticketing endpoint not found.")
    operation, required, optional, status = spec
    fields = _fields({} if body is None else body, required, optional)
    if operation is service.confirm_repair:
        fields["request_key"] = headers.get("idempotency-key")
    result = operation(conn, actor, *args, **fields)
    if operation is service.unlink_task:
        result = {"deleted": True, "ticket_id": result["ticket_id"], "task_id": result["task_id"]}
    return status, result


def _read_body(handler):
    if handler.command == "GET":
        return {}
    raw_length = handler.headers.get("Content-Length", "0")
    if not re.fullmatch(r"[0-9]{1,10}", raw_length) or int(raw_length) > 1024 * 1024:
        _invalid("Invalid JSON body length.")
    length = int(raw_length)
    if not length:
        return {}
    payload = handler.rfile.read(length)
    if len(payload) != length:
        _invalid("The request body is shorter than Content-Length.")
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        _invalid("The request body must contain valid UTF-8 JSON.")
    if not isinstance(value, dict):
        _invalid("The request body must be a JSON object.")
    return value


def handle_request(handler):
    try:
        body = _read_body(handler)
        with closing(db.connect()) as conn:
            db.migrate(conn)
            status, result = dispatch(conn, handler.command, handler.path, handler.headers, body)
    except TicketingError as exc:
        status, result = exc.status, {"error": {"code": exc.code, "message": str(exc)}}
    except (OSError, sqlite3.Error) as exc:
        handler.log_error("Ticketing database error: %s", exc)
        status, result = 500, {"error": {"code": "DATABASE_ERROR", "message": "Ticketing database unavailable."}}

    payload = json.dumps(result, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(payload)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(payload)
