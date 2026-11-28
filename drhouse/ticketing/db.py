"""SQLite connections and numbered schema migrations.

A future legacy import belongs in a new migration. Preserve existing states,
close metadata, history and disabled auto-close flags. Disable auto-close on
tickets whose history shows an unresolved reopen. Import links as RELATED
unless the history reliably establishes an existing required repair, in which
case use the task's last confirmation sequence as the link baseline. Preserve
recorded history and never synthesize confirmations from task status or invoke
ticket closure during an import.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import time


DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "ticketing.db"

MIGRATIONS = {
    1: (
        """CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY,
            project_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL CHECK (status IN (
                'OPEN','IN_PROGRESS','PENDING_APPROVAL','CLOSED','CANCELLED','ARCHIVED'
            )),
            auto_close_enabled INTEGER NOT NULL DEFAULT 1 CHECK (auto_close_enabled IN (0,1)),
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            closed_at TEXT,
            close_origin TEXT CHECK (close_origin IN ('MANUAL','AUTO')),
            close_reason TEXT,
            closed_by_task_id INTEGER REFERENCES tasks(id),
            closed_by_confirmation_id INTEGER REFERENCES task_confirmations(id)
        )""",
        """CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY,
            project_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('DIAGNOSTIC','REPAIR')),
            title TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('OPEN','IN_PROGRESS','DONE','FAILED','CANCELLED')),
            outcome TEXT,
            version INTEGER NOT NULL DEFAULT 1,
            confirmation_seq INTEGER NOT NULL DEFAULT 0,
            current_confirmation_id INTEGER REFERENCES task_confirmations(id),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS task_confirmations (
            id INTEGER PRIMARY KEY,
            task_id INTEGER NOT NULL REFERENCES tasks(id),
            seq INTEGER NOT NULL,
            confirmed_by TEXT NOT NULL,
            confirmed_at TEXT NOT NULL,
            verification_note TEXT NOT NULL,
            request_key TEXT NOT NULL,
            UNIQUE (task_id, seq)
        )""",
        """CREATE TABLE IF NOT EXISTS ticket_task_links (
            ticket_id INTEGER NOT NULL REFERENCES tickets(id),
            task_id INTEGER NOT NULL REFERENCES tasks(id),
            role TEXT NOT NULL CHECK (role IN ('RELATED','REQUIRED_REPAIR')),
            baseline_seq INTEGER NOT NULL DEFAULT 0,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (ticket_id, task_id)
        )""",
        """CREATE TABLE IF NOT EXISTS idempotency (
            key TEXT NOT NULL,
            actor TEXT NOT NULL,
            operation TEXT NOT NULL,
            project_id TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            response_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (project_id, actor, operation, key)
        )""",
        """CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY,
            project_id TEXT NOT NULL,
            operation_id TEXT NOT NULL,
            actor TEXT NOT NULL,
            origin TEXT NOT NULL CHECK (origin IN ('USER','SYSTEM')),
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL CHECK (entity_type IN ('ticket','task')),
            entity_id INTEGER NOT NULL,
            from_state TEXT,
            to_state TEXT,
            reason TEXT,
            data_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS tickets_by_project ON tickets(project_id, id)",
        "CREATE INDEX IF NOT EXISTS tasks_by_project ON tasks(project_id, id)",
        "CREATE INDEX IF NOT EXISTS links_by_task ON ticket_task_links(task_id, role, ticket_id)",
        "CREATE INDEX IF NOT EXISTS audit_by_entity ON audit(project_id, entity_type, entity_id, id)",
    ),
}


def _when_unlocked(operation):
    for attempt in range(7):
        try:
            return operation()
        except sqlite3.OperationalError as exc:
            if "database is locked" not in str(exc).lower() or attempt == 6:
                raise
            time.sleep(0.01 * 2**attempt)


def connect(path=None):
    """Open a connection for one caller or HTTP request."""
    path = path if path is not None else os.environ.get("DRHOUSE_TICKETING_DB", DEFAULT_DB)
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=0.15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        mode = _when_unlocked(lambda: conn.execute("PRAGMA journal_mode").fetchone()[0])
        if mode != "wal":
            _when_unlocked(lambda: conn.execute("PRAGMA journal_mode = WAL").fetchone())
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def transaction(conn, *, write=True):
    """Acquire the writer lock before evaluating state and roll back on any error."""
    if write:
        _when_unlocked(lambda: conn.execute("BEGIN IMMEDIATE"))
    else:
        conn.execute("BEGIN")
    try:
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def _applied_versions(conn):
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    ).fetchone() is None:
        return set()
    return {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}


def migrate(conn):
    if MIGRATIONS.keys() <= _when_unlocked(lambda: _applied_versions(conn)):
        return
    with transaction(conn):
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY)")
        applied = _applied_versions(conn)
        for version, statements in sorted(MIGRATIONS.items()):
            if version in applied:
                continue
            for statement in statements:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (?)", (version,))
