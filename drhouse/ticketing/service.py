"""Project-scoped ticketing operations over a connection from db.connect."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

from .db import transaction
from .models import LinkRole, Role, TaskKind, TaskStatus, TicketStatus, TicketingError


TERMINAL_TICKETS = {TicketStatus.CLOSED, TicketStatus.CANCELLED, TicketStatus.ARCHIVED}
CONFIRMABLE_TASKS = {TaskStatus.OPEN, TaskStatus.IN_PROGRESS, TaskStatus.DONE}
ACTIVE_TASKS = {TaskStatus.OPEN, TaskStatus.IN_PROGRESS}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _validation(message):
    raise TicketingError(400, "INVALID_REQUEST", message)


def _id(value, field):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        _validation(f"{field} must be a positive integer.")
    return value


def _text(value, field, *, required=False):
    if not isinstance(value, str) or (required and not value.strip()):
        _validation(f"{field} must be {'non-empty text' if required else 'text'}.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _validation(f"{field} must contain valid Unicode text.")
    return value.strip() if required else value


def _choice(enum, value, field):
    try:
        return enum(value)
    except ValueError:
        _validation(f"{field} must be one of {', '.join(enum)}.")


def _authorize(actor, *, supervisor=False):
    if actor.role == Role.VIEWER or (supervisor and actor.role != Role.SUPERVISOR):
        raise TicketingError(403, "FORBIDDEN", "Your role cannot perform this operation.")


def _conflict(message):
    raise TicketingError(409, "CONFLICT", message)


def _check_version(row, expected_version):
    if expected_version is not None and row["version"] != _id(expected_version, "expected_version"):
        _conflict("The version is stale. Reload the record before trying again.")


def _record(conn, actor, entity, entity_id):
    row = conn.execute(
        f"SELECT * FROM {entity}s WHERE id = ? AND project_id = ?",
        (_id(entity_id, f"{entity}_id"), actor.project_id),
    ).fetchone()
    if row is None:
        raise TicketingError(404, "NOT_FOUND", f"{entity.capitalize()} not found.")
    return row


def _ticket(row):
    return dict(row, auto_close_enabled=bool(row["auto_close_enabled"]))


def _update(conn, entity, row, timestamp=None, **fields):
    if fields:
        assignments = ", ".join(f"{field} = ?" for field in fields)
        return conn.execute(
            f"""UPDATE {entity}s SET {assignments}, version = version + 1, updated_at = ?
                WHERE id = ? AND project_id = ? RETURNING *""",
            (*fields.values(), timestamp or _now(), row["id"], row["project_id"]),
        ).fetchone()
    return row


def _audit(conn, actor, operation_id, action, entity, entity_id, *,
           from_state=None, to_state=None, reason=None, data=None, origin="USER"):
    conn.execute(
        """INSERT INTO audit (project_id, operation_id, actor, origin, action, entity_type,
                              entity_id, from_state, to_state, reason, data_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (actor.project_id, operation_id, actor.user_id, origin, action, entity, entity_id,
         from_state, to_state, reason, json.dumps(data or {}, ensure_ascii=False), _now()),
    )


def create_ticket(conn, actor, title, description="", status=TicketStatus.OPEN):
    _authorize(actor)
    status = _choice(TicketStatus, status, "status")
    if status == TicketStatus.CLOSED:
        _validation("Use the manual close action to close a ticket.")
    title = _text(title, "title", required=True)
    description = _text(description, "description")
    now = _now()
    with transaction(conn):
        row = conn.execute(
            """INSERT INTO tickets (project_id, title, description, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
            (actor.project_id, title, description, status, now, now),
        ).fetchone()
        return _ticket(row)


def list_tickets(conn, actor):
    return [_ticket(row) for row in conn.execute(
        "SELECT * FROM tickets WHERE project_id = ? ORDER BY id", (actor.project_id,)
    )]


def update_ticket(conn, actor, ticket_id, *, expected_version=None, **changes):
    if not changes or changes.keys() - {"title", "description", "status"}:
        _validation("Supply title, description or status to update a ticket.")
    with transaction(conn):
        ticket = _record(conn, actor, "ticket", ticket_id)
        _authorize(actor)
        _check_version(ticket, expected_version)
        if "title" in changes:
            changes["title"] = _text(changes["title"], "title", required=True)
        if "description" in changes:
            changes["description"] = _text(changes["description"], "description")
        status = ticket["status"]
        if "status" in changes:
            status = changes["status"] = _choice(TicketStatus, changes["status"], "status")
        leaving_approval = ticket["status"] == TicketStatus.PENDING_APPROVAL and status != ticket["status"]
        if leaving_approval:
            _authorize(actor, supervisor=True)
        if status != ticket["status"]:
            if status == TicketStatus.CLOSED:
                _validation("Use the manual close action to close a ticket.")
            if ticket["status"] in TERMINAL_TICKETS and status != TicketStatus.ARCHIVED:
                _conflict("A terminal ticket cannot make this status change.")
        result = _update(conn, "ticket", ticket, **changes)
        if leaving_approval:
            _audit(conn, actor, uuid4().hex, "TICKET_STATUS_CHANGED", "ticket", ticket_id,
                   from_state=ticket["status"], to_state=status)
        return _ticket(result)


def create_task(conn, actor, kind, title, status=TaskStatus.OPEN, outcome=None):
    _authorize(actor)
    kind = _choice(TaskKind, kind, "kind")
    status = _choice(TaskStatus, status, "status")
    title = _text(title, "title", required=True)
    if outcome is not None:
        outcome = _text(outcome, "outcome")
    now = _now()
    with transaction(conn):
        row = conn.execute(
            """INSERT INTO tasks (project_id, kind, title, status, outcome, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING *""",
            (actor.project_id, kind, title, status, outcome, now, now),
        ).fetchone()
        return dict(row)


def list_tasks(conn, actor):
    return [dict(row) for row in conn.execute(
        "SELECT * FROM tasks WHERE project_id = ? ORDER BY id", (actor.project_id,)
    )]


def update_task(conn, actor, task_id, *, expected_version=None, **changes):
    if not changes or changes.keys() - {"kind", "title", "status", "outcome"}:
        _validation("Supply kind, title, status or outcome to update a task.")
    with transaction(conn):
        task = _record(conn, actor, "task", task_id)
        _authorize(actor)
        _check_version(task, expected_version)
        if "kind" in changes:
            kind = changes["kind"] = _choice(TaskKind, changes["kind"], "kind")
            if kind != task["kind"]:
                if kind == TaskKind.DIAGNOSTIC and conn.execute(
                    """SELECT 1 FROM ticket_task_links
                       WHERE task_id = ? AND role = 'REQUIRED_REPAIR' LIMIT 1""", (task_id,)
                ).fetchone():
                    _conflict("Change the required repair links before changing the task kind.")
                changes["current_confirmation_id"] = None
        if "title" in changes:
            changes["title"] = _text(changes["title"], "title", required=True)
        if changes.get("outcome") is not None:
            changes["outcome"] = _text(changes["outcome"], "outcome")
        if "status" in changes:
            status = changes["status"] = _choice(TaskStatus, changes["status"], "status")
            if task["status"] not in ACTIVE_TASKS and status in ACTIVE_TASKS:
                _conflict("Use the reopen action to resume work on this task.")
            if status != TaskStatus.DONE:
                changes["current_confirmation_id"] = None
        return dict(_update(conn, "task", task, **changes))


def set_task_status(conn, actor, task_id, status, **changes):
    """Record diagnostic completion or any ordinary task status change."""
    return update_task(conn, actor, task_id, status=status, **changes)


def _link(conn, actor, ticket_id, task_id, action, role=None):
    with transaction(conn):
        _record(conn, actor, "ticket", ticket_id)
        task = _record(conn, actor, "task", task_id)
        if action != "UNLINKED":
            role = _choice(LinkRole, role, "role")
        _authorize(actor, supervisor=role == LinkRole.REQUIRED_REPAIR)
        if role == LinkRole.REQUIRED_REPAIR and task["kind"] != TaskKind.REPAIR:
            _validation("Only repair tasks can be required repairs.")
        previous = conn.execute(
            "SELECT * FROM ticket_task_links WHERE ticket_id = ? AND task_id = ?",
            (ticket_id, task_id),
        ).fetchone()
        if action == "LINKED":
            if previous is not None:
                _conflict("The ticket and task are already linked.")
            baseline = task["confirmation_seq"] if role == LinkRole.REQUIRED_REPAIR else 0
            result = conn.execute(
                """INSERT INTO ticket_task_links (ticket_id, task_id, role, baseline_seq,
                                                  created_by, created_at)
                   VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
                (ticket_id, task_id, role, baseline, actor.user_id, _now()),
            ).fetchone()
        elif previous is None:
            raise TicketingError(404, "NOT_FOUND", "Link not found.")
        elif action == "UNLINKED":
            conn.execute(
                "DELETE FROM ticket_task_links WHERE ticket_id = ? AND task_id = ?", (ticket_id, task_id)
            )
            result = previous
        else:
            if role == previous["role"]:
                return dict(previous)
            baseline = task["confirmation_seq"] if role == LinkRole.REQUIRED_REPAIR else 0
            result = conn.execute(
                """UPDATE ticket_task_links SET role = ?, baseline_seq = ?
                   WHERE ticket_id = ? AND task_id = ? RETURNING *""",
                (role, baseline, ticket_id, task_id),
            ).fetchone()
        _audit(conn, actor, uuid4().hex, action, "ticket", ticket_id,
               from_state=previous["role"] if previous else None, to_state=role,
               data={"ticket_id": ticket_id, "task_id": task_id, "baseline_seq": result["baseline_seq"]})
        return dict(result)


def link_task(conn, actor, ticket_id, task_id, role=LinkRole.RELATED):
    return _link(conn, actor, ticket_id, task_id, "LINKED", role)


def unlink_task(conn, actor, ticket_id, task_id):
    return _link(conn, actor, ticket_id, task_id, "UNLINKED")


def change_link_role(conn, actor, ticket_id, task_id, role):
    return _link(conn, actor, ticket_id, task_id, "LINK_ROLE_CHANGED", role)


def _current_confirmation(conn, task):
    row = conn.execute(
        """SELECT id, task_id, seq, confirmed_by, confirmed_at, verification_note
           FROM task_confirmations WHERE id = ? AND task_id = ?""",
        (task["current_confirmation_id"], task["id"]),
    ).fetchone()
    return dict(row) if row else None


def _required_repairs(conn, actor, ticket_id):
    return list(conn.execute(
        """SELECT task.id AS task_id, link.baseline_seq, c.id AS confirmation_id, c.seq
           FROM ticket_task_links AS link JOIN tasks AS task ON task.id = link.task_id
           LEFT JOIN task_confirmations AS c ON c.id = task.current_confirmation_id AND c.task_id = task.id
           WHERE link.ticket_id = ? AND task.project_id = ? AND link.role = 'REQUIRED_REPAIR'
           ORDER BY task.id""",
        (ticket_id, actor.project_id),
    ))


def _reason(code, reason, **details):
    return {"reason_code": code, "reason": reason, **details}


def _blocker(ticket, required, confirming_task_id=None):
    if ticket["status"] in TERMINAL_TICKETS:
        return _reason("TERMINAL_STATE", f"Ticket is {ticket['status']}.")
    if ticket["status"] == TicketStatus.PENDING_APPROVAL:
        return _reason("NEEDS_MANUAL_APPROVAL", "Ticket requires manual approval.")
    if not ticket["auto_close_enabled"]:
        return _reason("AUTO_CLOSE_DISABLED", "Automatic closure is disabled.")
    if not required:
        return _reason("NO_REQUIRED_LINKS", "Ticket has no required repairs.")
    pending = [
        row["task_id"] for row in required
        if row["task_id"] != confirming_task_id
        and (row["seq"] is None or row["seq"] <= row["baseline_seq"])
    ]
    if pending:
        return _reason("PENDING_REQUIRED_REPAIR", "Ticket is waiting for required repair confirmations.",
                       pending_task_ids=pending)
    return None


def _candidate_tickets(conn, actor, task_id):
    return conn.execute(
        """SELECT ticket.* FROM ticket_task_links AS link JOIN tickets AS ticket ON ticket.id = link.ticket_id
           WHERE link.task_id = ? AND ticket.project_id = ? AND link.role = 'REQUIRED_REPAIR'
           ORDER BY ticket.id""",
        (task_id, actor.project_id),
    )


def _impact(conn, actor, task_id, *, preview=False):
    eligible = []
    skipped = []
    for ticket in _candidate_tickets(conn, actor, task_id):
        required = _required_repairs(conn, actor, ticket["id"])
        blocker = _blocker(ticket, required, task_id if preview else None)
        if blocker:
            skipped.append(dict(blocker, ticket_id=ticket["id"]))
        else:
            eligible.append((ticket, required))
    return eligible, skipped


def get_ticket(conn, actor, ticket_id):
    with transaction(conn, write=False):
        ticket = _record(conn, actor, "ticket", ticket_id)
        links = []
        for row in conn.execute(
            """SELECT link.*, task.title, task.kind, task.status, task.current_confirmation_id
               FROM ticket_task_links AS link JOIN tasks AS task ON task.id = link.task_id
               WHERE link.ticket_id = ? AND task.project_id = ? ORDER BY task.id""",
            (ticket_id, actor.project_id),
        ):
            task = {key: row[key] for key in ("title", "kind", "status", "current_confirmation_id")}
            task["id"] = row["task_id"]
            confirmation = _current_confirmation(conn, task)
            required = row["role"] == LinkRole.REQUIRED_REPAIR
            links.append({
                "task": task, "role": row["role"], "baseline_seq": row["baseline_seq"],
                "confirmation": confirmation,
                "satisfied": bool(confirmation and confirmation["seq"] > row["baseline_seq"]) if required else None,
            })
        why = None
        if ticket["status"] not in TERMINAL_TICKETS:
            why = _blocker(ticket, _required_repairs(conn, actor, ticket_id))
            if why is None:
                why = _reason("AWAITING_CONFIRMATION", "A fresh repair confirmation can close this ticket.")
        return dict(_ticket(ticket), links=links, why_still_open=why)


def _confirmable(task):
    return task["kind"] == TaskKind.REPAIR and task["status"] in CONFIRMABLE_TASKS


def _preview(conn, actor, task):
    confirmable = _confirmable(task)
    result = {"confirmable": confirmable, "task_version": task["version"], "would_close": [], "skipped": [],
              "reason_code": None, "reason": None}
    if not confirmable:
        return dict(result, **_reason("TASK_NOT_CONFIRMABLE", "The task cannot be confirmed in its current state."))
    eligible, skipped = _impact(conn, actor, task["id"], preview=True)
    result.update(would_close=[row["id"] for row, _ in eligible], skipped=skipped)
    if not eligible and not skipped:
        result.update(_reason("NO_REQUIRED_LINKS", "The task is not a required repair for any ticket."))
    return result


def preview_confirm(conn, actor, task_id):
    with transaction(conn, write=False):
        return _preview(conn, actor, _record(conn, actor, "task", task_id))


def get_task(conn, actor, task_id):
    with transaction(conn, write=False):
        task = _record(conn, actor, "task", task_id)
        preview = _preview(conn, actor, task)
        would_close = set(preview["would_close"])
        can_help_close = would_close | {
            entry["ticket_id"] for entry in preview["skipped"] if entry["reason_code"] == "PENDING_REQUIRED_REPAIR"
        }
        links = []
        for row in conn.execute(
            """SELECT ticket.id, ticket.title, ticket.status, link.role, link.baseline_seq
               FROM ticket_task_links AS link JOIN tickets AS ticket ON ticket.id = link.ticket_id
               WHERE link.task_id = ? AND ticket.project_id = ? ORDER BY ticket.id""",
            (task_id, actor.project_id),
        ):
            links.append({
                "ticket": {key: row[key] for key in ("id", "title", "status")},
                "role": row["role"], "baseline_seq": row["baseline_seq"],
                "can_help_close": row["id"] in can_help_close,
                "would_close_on_confirm": row["id"] in would_close,
            })
        return dict(task, confirmation=_current_confirmation(conn, task), links=links, preview=preview)


def _close(conn, actor, ticket, operation_id, reason, *, task_id=None, confirmation_id=None, data=None):
    automatic = task_id is not None
    now = _now()
    updated = _update(
        conn, "ticket", ticket, timestamp=now, status=TicketStatus.CLOSED, closed_at=now,
        close_origin="AUTO" if automatic else "MANUAL", close_reason=reason,
        closed_by_task_id=task_id, closed_by_confirmation_id=confirmation_id,
    )
    _audit(conn, actor, operation_id, "TICKET_CLOSED", "ticket", ticket["id"],
           from_state=ticket["status"], to_state=TicketStatus.CLOSED, reason=reason,
           origin="SYSTEM" if automatic else "USER", data=data)
    return _ticket(updated)


def close_ticket(conn, actor, ticket_id, reason, *, expected_version=None):
    with transaction(conn):
        ticket = _record(conn, actor, "ticket", ticket_id)
        _authorize(actor, supervisor=True)
        _check_version(ticket, expected_version)
        reason = _text(reason, "reason", required=True)
        if ticket["status"] in TERMINAL_TICKETS:
            _conflict("The ticket is already in a terminal state.")
        return _close(conn, actor, ticket, uuid4().hex, reason)


def reopen_ticket(conn, actor, ticket_id, reason, *, expected_version=None):
    with transaction(conn):
        ticket = _record(conn, actor, "ticket", ticket_id)
        _authorize(actor, supervisor=True)
        _check_version(ticket, expected_version)
        reason = _text(reason, "reason", required=True)
        if ticket["status"] != TicketStatus.CLOSED:
            _conflict("Only closed tickets can be reopened.")
        previous_close = {key: ticket[key] for key in (
            "closed_at", "close_origin", "close_reason", "closed_by_task_id", "closed_by_confirmation_id"
        )}
        result = _update(conn, "ticket", ticket, status=TicketStatus.OPEN, auto_close_enabled=0,
                         **dict.fromkeys(previous_close))
        _audit(conn, actor, uuid4().hex, "TICKET_REOPENED", "ticket", ticket_id,
               from_state=ticket["status"], to_state=TicketStatus.OPEN, reason=reason,
               data={"previous_close": previous_close, "auto_close_enabled": False})
        return _ticket(result)


def enable_auto_close(conn, actor, ticket_id, reason=None, *, expected_version=None):
    with transaction(conn):
        ticket = _record(conn, actor, "ticket", ticket_id)
        _authorize(actor, supervisor=True)
        _check_version(ticket, expected_version)
        if reason is not None:
            reason = _text(reason, "reason")
        if ticket["auto_close_enabled"]:
            return _ticket(ticket)
        conn.execute(
            """UPDATE ticket_task_links AS link
               SET baseline_seq = (SELECT confirmation_seq FROM tasks WHERE id = link.task_id)
               WHERE ticket_id = ? AND role = 'REQUIRED_REPAIR'
                 AND task_id IN (SELECT id FROM tasks WHERE project_id = ?)""",
            (ticket_id, actor.project_id),
        )
        result = _update(conn, "ticket", ticket, auto_close_enabled=1)
        _audit(conn, actor, uuid4().hex, "AUTO_CLOSE_ENABLED", "ticket", ticket_id,
               from_state=ticket["status"], to_state=ticket["status"], reason=reason,
               data={"previously_enabled": bool(ticket["auto_close_enabled"])})
        return _ticket(result)


def reopen_task(conn, actor, task_id, reason=None, *, expected_version=None):
    with transaction(conn):
        task = _record(conn, actor, "task", task_id)
        _authorize(actor, supervisor=True)
        _check_version(task, expected_version)
        if reason is not None:
            reason = _text(reason, "reason")
        if task["status"] in ACTIVE_TASKS:
            _conflict("The task is already active.")
        result = _update(conn, "task", task, status=TaskStatus.IN_PROGRESS, current_confirmation_id=None)
        _audit(conn, actor, uuid4().hex, "TASK_REOPENED", "task", task_id,
               from_state=task["status"], to_state=TaskStatus.IN_PROGRESS, reason=reason,
               data={"previous_confirmation_id": task["current_confirmation_id"]})
        return dict(result)


def confirm_repair(conn, actor, task_id, expected_version, verification_note, request_key):
    _id(task_id, "task_id")
    _id(expected_version, "expected_version")
    note = _text(verification_note, "verification_note", required=True)
    request_key = _text(request_key, "Idempotency-Key", required=True)
    payload = json.dumps([task_id, expected_version, verification_note], ensure_ascii=False)
    request_hash = sha256(payload.encode()).hexdigest()
    identity = (actor.project_id, actor.user_id, "confirm_repair", request_key)
    with transaction(conn):
        saved = conn.execute(
            """SELECT request_hash, response_json FROM idempotency
               WHERE project_id = ? AND actor = ? AND operation = ? AND key = ?""", identity,
        ).fetchone()
        if saved is not None:
            _authorize(actor, supervisor=True)
            if saved["request_hash"] != request_hash:
                raise TicketingError(422, "IDEMPOTENCY_KEY_REUSED",
                                     "This idempotency key was used with a different request.")
            return json.loads(saved["response_json"])
        task = _record(conn, actor, "task", task_id)
        _authorize(actor, supervisor=True)
        _check_version(task, expected_version)
        if not _confirmable(task):
            _conflict("The task cannot be confirmed in its current kind or status.")

        operation_id = uuid4().hex
        seq = task["confirmation_seq"] + 1
        now = _now()
        confirmation_id = conn.execute(
            """INSERT INTO task_confirmations (task_id, seq, confirmed_by, confirmed_at,
                                               verification_note, request_key)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (task_id, seq, actor.user_id, now, note, request_key),
        ).lastrowid
        updated = _update(conn, "task", task, timestamp=now, status=TaskStatus.DONE,
                          confirmation_seq=seq, current_confirmation_id=confirmation_id)
        _audit(conn, actor, operation_id, "REPAIR_CONFIRMED", "task", task_id,
               from_state=task["status"], to_state=TaskStatus.DONE, reason=note,
               data={"confirmation_id": confirmation_id, "seq": seq})

        eligible, skipped = _impact(conn, actor, task_id)
        closed = []
        for ticket, required in eligible:
            data = {
                "confirmed_by": actor.user_id, "task_id": task_id, "confirmation_id": confirmation_id,
                "other_confirmations": [
                    {key: row[key] for key in ("task_id", "confirmation_id", "seq")}
                    for row in required if row["task_id"] != task_id
                ],
            }
            _close(conn, actor, ticket, operation_id, note, task_id=task_id,
                   confirmation_id=confirmation_id, data=data)
            closed.append(ticket["id"])
        result = {
            "confirmation": {"id": confirmation_id, "seq": seq}, "task_version": updated["version"],
            "closed": closed, "skipped": skipped, "operation_id": operation_id,
            "closed_count": len(closed), "skipped_count": len(skipped),
        }
        conn.execute(
            """INSERT INTO idempotency (project_id, actor, operation, key, request_hash, response_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (*identity, request_hash, json.dumps(result, ensure_ascii=False), now),
        )
        return result


def list_audit(conn, actor, entity, entity_id):
    if entity not in ("ticket", "task"):
        _validation("entity must be ticket or task.")
    with transaction(conn, write=False):
        _record(conn, actor, entity, entity_id)
        result = []
        for row in conn.execute(
            """SELECT * FROM audit WHERE project_id = ? AND entity_type = ? AND entity_id = ? ORDER BY id""",
            (actor.project_id, entity, entity_id),
        ):
            entry = dict(row)
            entry["data"] = json.loads(entry.pop("data_json"))
            result.append(entry)
        return result
