from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3
from threading import Barrier, Event

import pytest

from drhouse.ticketing import db, service as s
from drhouse.ticketing.models import Actor, TicketingError


SUPERVISOR = Actor("supervisor", "supervisor", "demo")
OPERATOR = Actor("operator", "operator", "demo")
VIEWER = Actor("viewer", "viewer", "demo")
OTHER = Actor("supervisor", "supervisor", "other")


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "ticketing.db"
    with closing(db.connect(path)) as conn:
        db.migrate(conn)
        yield conn, path


def ticket(conn, title="Outage", **kwargs):
    return s.create_ticket(conn, OPERATOR, title, **kwargs)["id"]


def repair(conn, title="Repair"):
    return s.create_task(conn, OPERATOR, "REPAIR", title)["id"]


def required(conn, ticket_id, task_id):
    return s.link_task(conn, SUPERVISOR, ticket_id, task_id, "REQUIRED_REPAIR")


def confirm(conn, task_id, *, version=1, key=None, note="Restored service"):
    return s.confirm_repair(conn, SUPERVISOR, task_id, version, note, key or f"repair-{task_id}-{version}")


def detail(conn, ticket_id):
    return s.get_ticket(conn, VIEWER, ticket_id)


def audit(conn, entity, entity_id, action):
    return [row for row in s.list_audit(conn, VIEWER, entity, entity_id) if row["action"] == action]


def expect_error(status, operation, *args, **kwargs):
    with pytest.raises(TicketingError) as caught:
        operation(*args, **kwargs)
    assert caught.value.status == status


def test_one_confirmation_closes_three_tickets_and_audits_each(database):
    conn, _ = database
    task_id = repair(conn)
    ids = [ticket(conn, f"Outage {number}") for number in range(3)]
    for ticket_id in ids:
        required(conn, ticket_id, task_id)
    assert s.preview_confirm(conn, VIEWER, task_id)["would_close"] == ids
    assert not audit(conn, "task", task_id, "REPAIR_CONFIRMED")
    result = confirm(conn, task_id)
    assert result["closed"] == ids
    assert result["closed_count"] == 3 and result["skipped_count"] == 0
    assert result["confirmation"]["seq"] == 1 and result["task_version"] == 2
    assert audit(conn, "task", task_id, "REPAIR_CONFIRMED")[0]["operation_id"] == result["operation_id"]
    for ticket_id in ids:
        record = detail(conn, ticket_id)
        assert (record["status"], record["close_origin"], record["closed_by_task_id"]) == ("CLOSED", "AUTO", task_id)
        assert record["closed_by_confirmation_id"] == result["confirmation"]["id"]
        assert record["closed_at"] and record["close_reason"]
        entry, = audit(conn, "ticket", ticket_id, "TICKET_CLOSED")
        assert entry["origin"] == "SYSTEM"
        assert entry["operation_id"] == result["operation_id"]
        assert entry["data"]["confirmed_by"] == SUPERVISOR.user_id
        assert entry["data"]["confirmation_id"] == result["confirmation"]["id"]


def test_two_required_repairs_and_other_confirmation_in_audit(database):
    conn, _ = database
    ticket_id = ticket(conn, status="IN_PROGRESS")
    a, b = repair(conn, "Repair A"), repair(conn, "Repair B")
    required(conn, ticket_id, a)
    required(conn, ticket_id, b)
    link, = s.get_task(conn, VIEWER, a)["links"]
    assert link["can_help_close"] and not link["would_close_on_confirm"]
    first = confirm(conn, a)
    assert first["closed"] == []
    assert first["skipped"][0]["reason_code"] == "PENDING_REQUIRED_REPAIR"
    assert first["skipped"][0]["pending_task_ids"] == [b]
    assert detail(conn, ticket_id)["status"] == "IN_PROGRESS"
    assert s.preview_confirm(conn, VIEWER, b)["would_close"] == [ticket_id]
    second = confirm(conn, b)
    assert second["closed"] == [ticket_id]
    assert audit(conn, "ticket", ticket_id, "TICKET_CLOSED")[0]["data"]["other_confirmations"] == [
        {"task_id": a, "confirmation_id": first["confirmation"]["id"], "seq": 1}
    ]


def test_related_tickets_are_context_and_zero_candidates_still_confirms(database):
    conn, _ = database
    a, b = ticket(conn, "Required"), ticket(conn, "Context")
    task_id = repair(conn)
    required(conn, a, task_id)
    link = s.link_task(conn, OPERATOR, b, task_id)
    assert link["role"] == "RELATED"
    assert detail(conn, b)["why_still_open"]["reason_code"] == "NO_REQUIRED_LINKS"
    assert s.get_task(conn, VIEWER, task_id)["links"][1]["would_close_on_confirm"] is False
    result = confirm(conn, task_id)
    assert result["closed"] == [a] and result["skipped"] == []
    assert detail(conn, b)["status"] == "OPEN"
    context_only = repair(conn, "Additional context")
    s.link_task(conn, OPERATOR, b, context_only)
    assert s.preview_confirm(conn, VIEWER, context_only)["reason_code"] == "NO_REQUIRED_LINKS"
    result = confirm(conn, context_only)
    assert result["closed"] == result["skipped"] == []
    assert result["confirmation"]["seq"] == 1


def test_non_confirmation_actions_do_not_close_and_candidate_reasons(database):
    conn, _ = database
    task_id = repair(conn)
    blocked = ticket(conn)
    failed, cancelled, generic = (repair(conn, label) for label in ("Failed", "Cancelled", "Generic"))
    for other in (task_id, failed, cancelled, generic):
        required(conn, blocked, other)
    diagnostic = s.create_task(conn, OPERATOR, "DIAGNOSTIC", "Measure signal")["id"]
    s.link_task(conn, OPERATOR, blocked, diagnostic)
    assert s.set_task_status(conn, OPERATOR, diagnostic, "DONE", outcome="Measured")["outcome"] == "Measured"
    expect_error(400, required, conn, blocked, diagnostic)
    expect_error(409, confirm, conn, diagnostic, version=2)
    expect_error(409, s.update_task, conn, OPERATOR, task_id, kind="DIAGNOSTIC")
    for other, status in ((failed, "FAILED"), (cancelled, "CANCELLED"), (generic, "DONE")):
        s.set_task_status(conn, OPERATOR, other, status)
    for other in (failed, cancelled):
        expect_error(409, confirm, conn, other, version=2)
    assert detail(conn, blocked)["status"] == "OPEN"

    closed, archived, cancelled_ticket, pending = [
        ticket(conn, status=status) for status in ("OPEN", "ARCHIVED", "CANCELLED", "PENDING_APPROVAL")
    ]
    for ticket_id in (closed, archived, cancelled_ticket, pending):
        required(conn, ticket_id, task_id)
    original = s.close_ticket(conn, SUPERVISOR, closed, "Approved manually")
    disabled = ticket(conn)
    required(conn, disabled, task_id)
    s.close_ticket(conn, SUPERVISOR, disabled, "Initially resolved")
    s.reopen_ticket(conn, SUPERVISOR, disabled, "Recurring")
    result = confirm(conn, task_id)
    assert result["closed"] == []
    assert {row["ticket_id"]: row["reason_code"] for row in result["skipped"]} == {
        blocked: "PENDING_REQUIRED_REPAIR", closed: "TERMINAL_STATE", archived: "TERMINAL_STATE",
        cancelled_ticket: "TERMINAL_STATE", pending: "NEEDS_MANUAL_APPROVAL", disabled: "AUTO_CLOSE_DISABLED",
    }
    assert result["skipped"][0]["pending_task_ids"] == [failed, cancelled, generic]
    assert detail(conn, closed) == dict(original, links=detail(conn, closed)["links"], why_still_open=None)
    assert len(audit(conn, "ticket", closed, "TICKET_CLOSED")) == 1
    assert not audit(conn, "ticket", archived, "TICKET_CLOSED")
    assert s.close_ticket(conn, SUPERVISOR, pending, "Manually approved")["status"] == "CLOSED"


@pytest.mark.parametrize("status", ["OPEN", "IN_PROGRESS", "CANCELLED", "ARCHIVED"])
def test_leaving_pending_approval_requires_supervisor_and_is_audited(database, status):
    conn, _ = database
    ticket_id = ticket(conn, status="PENDING_APPROVAL")
    original = detail(conn, ticket_id)
    with pytest.raises(TicketingError) as caught:
        s.update_ticket(conn, OPERATOR, ticket_id, status=status)
    assert (caught.value.status, caught.value.code) == (403, "FORBIDDEN")
    assert detail(conn, ticket_id) == original
    assert s.list_audit(conn, VIEWER, "ticket", ticket_id) == []

    assert s.update_ticket(conn, SUPERVISOR, ticket_id, status=status)["status"] == status
    event, = audit(conn, "ticket", ticket_id, "TICKET_STATUS_CHANGED")
    assert event["actor"] == SUPERVISOR.user_id
    assert event["from_state"] == "PENDING_APPROVAL" and event["to_state"] == status


@pytest.mark.parametrize("upgrade", [False, True])
@pytest.mark.parametrize("remove", ["unlink", "downgrade"])
def test_an_old_confirmation_does_not_count_and_link_mutation_never_closes(database, upgrade, remove):
    conn, _ = database
    ticket_id = ticket(conn)
    old, new = repair(conn, "Already confirmed"), repair(conn, "New work")
    original = confirm(conn, old)
    if upgrade:
        s.link_task(conn, OPERATOR, ticket_id, old)
        link = s.change_link_role(conn, SUPERVISOR, ticket_id, old, "REQUIRED_REPAIR")
    else:
        link = required(conn, ticket_id, old)
    assert link["baseline_seq"] == original["confirmation"]["seq"]
    assert detail(conn, ticket_id)["links"][0]["satisfied"] is False
    required(conn, ticket_id, new)
    assert confirm(conn, new)["skipped"][0]["pending_task_ids"] == [old]
    if remove == "unlink":
        s.unlink_task(conn, OPERATOR, ticket_id, old)
        action = "UNLINKED"
    else:
        s.change_link_role(conn, OPERATOR, ticket_id, old, "RELATED")
        action = "LINK_ROLE_CHANGED"
    assert audit(conn, "ticket", ticket_id, action)[-1]["data"]["task_id"] == old
    assert detail(conn, ticket_id)["status"] == "OPEN"
    assert not audit(conn, "ticket", ticket_id, "TICKET_CLOSED")
    assert s.update_task(conn, OPERATOR, old, kind="DIAGNOSTIC")["kind"] == "DIAGNOSTIC"
    assert confirm(conn, new, version=2)["closed"] == [ticket_id]


def test_reopening_or_failing_a_required_task_invalidates_current_confirmation(database):
    conn, _ = database
    open_ticket, closed_ticket = ticket(conn, "Two repairs"), ticket(conn, "One repair")
    a, b = repair(conn, "Repair A"), repair(conn, "Repair B")
    for ticket_id in (open_ticket, closed_ticket):
        required(conn, ticket_id, a)
    required(conn, open_ticket, b)
    first = confirm(conn, a)
    assert first["closed"] == [closed_ticket]
    reopened = s.reopen_task(conn, SUPERVISOR, a)
    assert reopened["current_confirmation_id"] is None
    assert reopened["version"] == 3 and reopened["confirmation_seq"] == 1
    assert confirm(conn, a) == first
    expect_error(409, confirm, conn, a, key="late-command")
    assert confirm(conn, b)["skipped"][0]["pending_task_ids"] == [a]
    assert confirm(conn, a, version=3)["closed"] == [open_ticket]
    assert detail(conn, closed_ticket)["closed_by_confirmation_id"] == first["confirmation"]["id"]
    s.set_task_status(conn, OPERATOR, a, "FAILED", outcome="Fault returned")
    assert s.get_task(conn, VIEWER, a)["confirmation"] is None
    assert conn.execute("SELECT count(*) FROM task_confirmations WHERE task_id = ?", (a,)).fetchone()[0] == 2


def test_reenable_requires_fresh_confirmations_for_all_current_repairs(database):
    conn, _ = database
    ticket_id = ticket(conn)
    a, b = repair(conn, "Repair A"), repair(conn, "Repair B")
    required(conn, ticket_id, a)
    required(conn, ticket_id, b)
    confirm(conn, a)
    closed = confirm(conn, b)
    s.reopen_ticket(conn, SUPERVISOR, ticket_id, "Recurring outage")
    assert confirm(conn, b, version=2)["skipped"][0]["reason_code"] == "AUTO_CLOSE_DISABLED"
    enabled = s.enable_auto_close(conn, SUPERVISOR, ticket_id)
    assert enabled["auto_close_enabled"] is True and enabled["status"] == "OPEN"
    assert [link["baseline_seq"] for link in detail(conn, ticket_id)["links"]] == [1, 2]
    assert confirm(conn, b) == closed
    assert confirm(conn, a, version=2)["skipped"][0]["pending_task_ids"] == [b]
    assert confirm(conn, b, version=3)["closed"] == [ticket_id]
    assert len(audit(conn, "ticket", ticket_id, "AUTO_CLOSE_ENABLED")) == 1


def test_enabling_auto_close_twice_preserves_ticket_and_repair_baselines(database):
    conn, _ = database
    ticket_id = ticket(conn)
    a, b = repair(conn, "Repair A"), repair(conn, "Repair B")
    required(conn, ticket_id, a)
    required(conn, ticket_id, b)
    s.close_ticket(conn, SUPERVISOR, ticket_id, "Previously resolved")
    s.reopen_ticket(conn, SUPERVISOR, ticket_id, "Recurring outage")
    enabled = s.enable_auto_close(conn, SUPERVISOR, ticket_id)
    confirm(conn, a)
    before = detail(conn, ticket_id)
    history = s.list_audit(conn, VIEWER, "ticket", ticket_id)

    assert s.enable_auto_close(conn, SUPERVISOR, ticket_id) == enabled
    assert detail(conn, ticket_id) == before
    assert s.list_audit(conn, VIEWER, "ticket", ticket_id) == history
    assert confirm(conn, b)["closed"] == [ticket_id]


def _parallel(path, first, second):
    barrier = Barrier(2)

    def run(operation):
        with closing(db.connect(path)) as conn:
            barrier.wait(timeout=10)
            return operation(conn)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(run, operation) for operation in (first, second)]
        return [job.result(timeout=15) for job in pending]


def _ordered_writes(path, first, second):
    """Hold the first SQLite writer until the second connection retries BEGIN."""
    holding, retried, release = Event(), Event(), Event()

    def run(operation, is_first):
        with closing(db.connect(path)) as conn:
            conn.execute("PRAGMA busy_timeout = 0")
            begins = 0

            def trace(sql):
                nonlocal begins
                if is_first and sql.lstrip().startswith("INSERT INTO audit"):
                    holding.set()
                    release.wait(timeout=10)
                if not is_first and sql == "BEGIN IMMEDIATE":
                    begins += 1
                    if begins == 2:
                        retried.set()

            conn.set_trace_callback(trace)
            return operation(conn)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_job = pool.submit(run, first, True)
        try:
            assert holding.wait(timeout=8)
            second_job = pool.submit(run, second, False)
            assert retried.wait(timeout=3)
        finally:
            release.set()
        return first_job.result(timeout=10), second_job.result(timeout=10)


def test_concurrent_required_repairs_close_exactly_once(database):
    conn, path = database
    ticket_id = ticket(conn)
    a, b = repair(conn, "Repair A"), repair(conn, "Repair B")
    required(conn, ticket_id, a)
    required(conn, ticket_id, b)
    results = _parallel(path, lambda c: confirm(c, a), lambda c: confirm(c, b))
    assert sorted(result["closed"] for result in results) == [[], [ticket_id]]
    assert detail(conn, ticket_id)["status"] == "CLOSED"
    assert len(audit(conn, "ticket", ticket_id, "TICKET_CLOSED")) == 1


def test_concurrent_and_sequential_replays_have_no_duplicate_side_effects(database):
    conn, path = database
    ticket_id, task_id = ticket(conn), repair(conn)
    required(conn, ticket_id, task_id)
    first, second = _parallel(path, lambda c: confirm(c, task_id), lambda c: confirm(c, task_id))
    assert first == second == confirm(conn, task_id)
    assert first["closed"] == [ticket_id]
    expect_error(422, confirm, conn, task_id, note="Different payload")
    expect_error(409, confirm, conn, task_id, key="new-command-with-stale-version")
    assert conn.execute("SELECT count(*) FROM task_confirmations").fetchone()[0] == 1
    assert len(audit(conn, "ticket", ticket_id, "TICKET_CLOSED")) == 1
    assert len(audit(conn, "task", task_id, "REPAIR_CONFIRMED")) == 1


def test_reused_confirmation_key_is_rejected_before_missing_task_lookup(database):
    conn, _ = database
    task_id = repair(conn)
    confirm(conn, task_id, key="used")

    with pytest.raises(TicketingError) as caught:
        confirm(conn, task_id + 1, key="used")
    assert (caught.value.status, caught.value.code) == (422, "IDEMPOTENCY_KEY_REUSED")
    expect_error(404, confirm, conn, task_id + 1, key="unused")


@pytest.mark.parametrize("confirm_first", [True, False])
def test_reopen_racing_confirmation_obeys_writer_order(database, confirm_first):
    conn, path = database
    ticket_id, task_id = ticket(conn), repair(conn)
    required(conn, ticket_id, task_id)

    def reopen(c):
        return s.reopen_ticket(c, SUPERVISOR, ticket_id, "Signal lost again")

    def verify(c):
        return confirm(c, task_id)

    if confirm_first:
        result, _ = _ordered_writes(path, verify, reopen)
        assert result["closed"] == [ticket_id]
        origin = "SYSTEM"
    else:
        s.close_ticket(conn, SUPERVISOR, ticket_id, "Initial closure")
        _, result = _ordered_writes(path, reopen, verify)
        assert result["skipped"][0]["reason_code"] == "AUTO_CLOSE_DISABLED"
        origin = "USER"
    assert detail(conn, ticket_id)["status"] == "OPEN"
    assert detail(conn, ticket_id)["auto_close_enabled"] is False
    closure, = audit(conn, "ticket", ticket_id, "TICKET_CLOSED")
    reopened, = audit(conn, "ticket", ticket_id, "TICKET_REOPENED")
    assert closure["origin"] == origin and closure["id"] < reopened["id"]


@pytest.mark.parametrize("confirm_first", [True, False])
def test_task_reopen_racing_confirmation_obeys_version_check(database, confirm_first):
    conn, path = database
    ticket_id, task_id = ticket(conn), repair(conn)
    confirm(conn, task_id)
    required(conn, ticket_id, task_id)

    def reopen(c):
        return s.reopen_task(c, SUPERVISOR, task_id)

    if confirm_first:
        result, _ = _ordered_writes(path, lambda c: confirm(c, task_id, version=2), reopen)
        assert result["closed"] == [ticket_id]
        assert detail(conn, ticket_id)["status"] == "CLOSED"
    else:
        _ordered_writes(path, reopen, lambda c: expect_error(409, confirm, c, task_id, version=2))
        assert detail(conn, ticket_id)["status"] == "OPEN"
    assert s.get_task(conn, VIEWER, task_id)["current_confirmation_id"] is None


@pytest.mark.parametrize("edit", ["link", "unlink", "role", "enable"])
@pytest.mark.parametrize("edit_first", [True, False])
def test_link_changes_and_enable_racing_confirmation_use_current_state(database, edit, edit_first):
    conn, path = database
    ticket_id, task_id = ticket(conn), repair(conn)
    if edit in ("unlink", "enable"):
        required(conn, ticket_id, task_id)
    elif edit == "role":
        s.link_task(conn, OPERATOR, ticket_id, task_id)
    if edit == "enable":
        s.close_ticket(conn, SUPERVISOR, ticket_id, "Previously resolved")
        s.reopen_ticket(conn, SUPERVISOR, ticket_id, "Recurring")

    def mutate(c):
        if edit == "link":
            return required(c, ticket_id, task_id)
        if edit == "unlink":
            return s.unlink_task(c, OPERATOR, ticket_id, task_id)
        if edit == "role":
            return s.change_link_role(c, SUPERVISOR, ticket_id, task_id, "REQUIRED_REPAIR")
        return s.enable_auto_close(c, SUPERVISOR, ticket_id)

    def verify(c):
        return confirm(c, task_id)

    if edit_first:
        _, result = _ordered_writes(path, mutate, verify)
    else:
        result, _ = _ordered_writes(path, verify, mutate)
    should_close = edit_first != (edit == "unlink")
    assert result["closed"] == ([ticket_id] if should_close else [])
    assert detail(conn, ticket_id)["status"] == ("CLOSED" if should_close else "OPEN")
    if edit != "unlink" and not edit_first:
        assert detail(conn, ticket_id)["links"][0]["baseline_seq"] == 1
    closed = audit(conn, "ticket", ticket_id, "TICKET_CLOSED")
    assert sum(row["origin"] == "SYSTEM" for row in closed) == int(should_close)


def test_failure_on_second_close_audit_rolls_back_entire_confirmation(database):
    conn, _ = database
    task_id = repair(conn)
    a, b = ticket(conn, "Outage A"), ticket(conn, "Outage B")
    required(conn, a, task_id)
    required(conn, b, task_id)
    before = list(conn.iterdump())
    conn.execute(f"""CREATE TEMP TRIGGER fail_second_audit BEFORE INSERT ON audit
                     WHEN NEW.action = 'TICKET_CLOSED' AND NEW.entity_id = {b}
                     BEGIN SELECT RAISE(ABORT, 'injected audit failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="injected audit failure"):
        confirm(conn, task_id)
    assert list(conn.iterdump()) == before
    conn.execute("DROP TRIGGER fail_second_audit")
    assert confirm(conn, task_id)["closed"] == [a, b]


def test_authorization_and_project_scope(database):
    conn, _ = database
    local_ticket, local_task = ticket(conn), repair(conn)
    foreign_ticket = s.create_ticket(conn, OTHER, "Other ticket")["id"]
    foreign_task = s.create_task(conn, OTHER, "REPAIR", "Other repair")["id"]
    required(conn, local_ticket, local_task)
    assert [record["id"] for record in s.list_tickets(conn, VIEWER)] == [local_ticket]
    assert [record["id"] for record in s.list_tasks(conn, VIEWER)] == [local_task]
    for operation, args in (
        (s.get_ticket, (foreign_ticket,)), (s.get_task, (foreign_task,)),
        (s.preview_confirm, (foreign_task,)), (s.list_audit, ("ticket", foreign_ticket)),
        (s.update_ticket, (foreign_ticket,)), (s.confirm_repair, (foreign_task, 1, "Verified", "key")),
        (s.link_task, (local_ticket, foreign_task)), (s.unlink_task, (foreign_ticket, local_task)),
        (s.change_link_role, (foreign_ticket, local_task, "RELATED")),
    ):
        kwargs = {"title": "Unauthorized"} if operation is s.update_ticket else {}
        expect_error(404, operation, conn, SUPERVISOR, *args, **kwargs)

    for operation, args in (
        (s.create_ticket, ("Viewer writes",)), (s.create_task, ("REPAIR", "Viewer writes")),
        (s.set_task_status, (local_task, "DONE")), (s.unlink_task, (local_ticket, local_task)),
    ):
        expect_error(403, operation, conn, VIEWER, *args)

    for operation, args in (
        (s.confirm_repair, (local_task, 1, "Verified", "key")),
        (s.change_link_role, (local_ticket, local_task, "REQUIRED_REPAIR")),
        (s.link_task, (local_ticket, local_task, "REQUIRED_REPAIR")),
        (s.close_ticket, (local_ticket, "Manual closure")), (s.reopen_ticket, (local_ticket, "Recurring")),
        (s.enable_auto_close, (local_ticket,)), (s.reopen_task, (local_task,)),
    ):
        expect_error(403, operation, conn, OPERATOR, *args)
    confirm(conn, local_task, key="key")
    expect_error(403, s.confirm_repair, conn, Actor("supervisor", "viewer", "demo"),
                 local_task, 1, "Restored service", "key")
    assert not s.list_audit(conn, OTHER, "task", foreign_task)
    assert s.confirm_repair(conn, OTHER, foreign_task, 1, "Other payload", "key")["closed"] == []


def test_migrations_are_idempotent_on_empty_and_populated_databases(database):
    conn, path = database
    db.migrate(conn)
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    archived, existing, disabled = ticket(conn, status="ARCHIVED"), ticket(conn), ticket(conn)
    old_task, new_task = repair(conn), repair(conn)
    required(conn, archived, old_task)
    confirm(conn, old_task)
    required(conn, existing, new_task)
    s.close_ticket(conn, SUPERVISOR, disabled, "Originally resolved")
    s.reopen_ticket(conn, SUPERVISOR, disabled, "Recurring outage")
    original = list(conn.iterdump())
    # Also exercise migration 1 against populated tables without a version marker.
    conn.execute("DELETE FROM schema_migrations WHERE version = 1")
    with closing(db.connect(path)) as reopened:
        db.migrate(reopened)
        db.migrate(reopened)
        assert list(reopened.iterdump()) == original
        assert reopened.execute("PRAGMA foreign_key_check").fetchall() == []
        assert detail(reopened, disabled)["auto_close_enabled"] is False
        assert confirm(reopened, new_task)["closed"] == [existing]
