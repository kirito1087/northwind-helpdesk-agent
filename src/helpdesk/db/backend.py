"""Storage behind the MCP server.

Two implementations of one interface. Postgres when HELPDESK_DB_URL is set, an
in-file SQLite database otherwise, so the tests and the demo run in a sandbox
with no database server.

Every query here is parameterised. Nothing in this file builds SQL by string
concatenation, which is why a ticket titled `'; DROP TABLE tickets; --` is stored
as text and the table is still there afterwards. test_mcp_tools.py proves it.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from typing import Any, Protocol

log = logging.getLogger(__name__)

CATEGORIES = ["hardware", "software", "network", "access", "payroll", "hr", "facilities", "other"]
PRIORITIES = ["low", "normal", "high", "urgent"]
STATUSES = ["open", "in_progress", "resolved", "closed"]


class BackendError(RuntimeError):
    pass


class Backend(Protocol):
    label: str

    def get_employee(self, email: str) -> dict | None: ...
    def list_assets(self, email: str) -> list[dict]: ...
    def create_ticket(self, employee_email: str, title: str, category: str,
                      priority: str, description: str) -> dict: ...
    def list_tickets(self, employee_email: str, status: str | None = None) -> list[dict]: ...
    def update_ticket_status(self, ticket_id: int, status: str) -> dict | None: ...
    def search_employees(self, department: str) -> list[dict]: ...
    def get_policy_acknowledgements(self, email: str) -> list[dict]: ...


SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL, department TEXT NOT NULL,
    title TEXT NOT NULL, manager_email TEXT, location TEXT NOT NULL,
    start_date TEXT NOT NULL, employment_type TEXT NOT NULL DEFAULT 'full-time'
);
CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, asset_tag TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
    model TEXT NOT NULL, assigned_email TEXT, issued_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, employee_email TEXT NOT NULL, title TEXT NOT NULL,
    category TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'normal',
    description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS policy_acknowledgements (
    id INTEGER PRIMARY KEY AUTOINCREMENT, employee_email TEXT NOT NULL,
    policy_slug TEXT NOT NULL, acknowledged_on TEXT NOT NULL
);
"""

_EMPLOYEE_COLS = "email, full_name, department, title, manager_email, location, start_date, employment_type"
_TICKET_COLS = "id, employee_email, title, category, priority, description, status, created_at"


def _row_to_dict(cursor, row) -> dict:
    return {description[0]: row[index] for index, description in enumerate(cursor.description)}


def _validate_choice(value: str, allowed: list[str], field: str) -> str:
    normalised = (value or "").strip().lower()
    if normalised not in allowed:
        raise BackendError(f"{field} must be one of: {', '.join(allowed)}")
    return normalised


def _validate_email(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if "@" not in cleaned or " " in cleaned or len(cleaned) > 254:
        raise BackendError("employee_email must be a valid email address")
    return cleaned


class SQLiteBackend:
    label = "sqlite"

    def __init__(self, path: str | None = None, seed: bool = True) -> None:
        self.path = path or os.environ.get("HELPDESK_SQLITE_PATH") or ":memory:"
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA_SQLITE)
        if seed:
            self._seed()

    def _seed(self) -> None:
        from .seed_data import ACKS, ASSETS, EMPLOYEES, TICKETS

        cursor = self._conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM employees")
        if cursor.fetchone()[0]:
            return
        cursor.executemany(
            f"INSERT INTO employees ({_EMPLOYEE_COLS}) VALUES (?,?,?,?,?,?,?,?)", EMPLOYEES
        )
        cursor.executemany(
            "INSERT INTO assets (asset_tag, kind, model, assigned_email, issued_on) VALUES (?,?,?,?,?)",
            ASSETS,
        )
        cursor.executemany(
            "INSERT INTO tickets (employee_email, title, category, priority, description, status) "
            "VALUES (?,?,?,?,?,?)",
            TICKETS,
        )
        cursor.executemany(
            "INSERT INTO policy_acknowledgements (employee_email, policy_slug, acknowledged_on) "
            "VALUES (?,?,?)",
            ACKS,
        )
        self._conn.commit()

    # --- reads -------------------------------------------------------------
    def get_employee(self, email: str) -> dict | None:
        cursor = self._conn.execute(
            f"SELECT {_EMPLOYEE_COLS} FROM employees WHERE email = ?", (_validate_email(email),)
        )
        row = cursor.fetchone()
        return _row_to_dict(cursor, row) if row else None

    def list_assets(self, email: str) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT asset_tag, kind, model, issued_on FROM assets WHERE assigned_email = ? "
            "ORDER BY issued_on DESC",
            (_validate_email(email),),
        )
        return [_row_to_dict(cursor, row) for row in cursor.fetchall()]

    def list_tickets(self, employee_email: str, status: str | None = None) -> list[dict]:
        sql = f"SELECT {_TICKET_COLS} FROM tickets WHERE employee_email = ?"
        params: list[Any] = [_validate_email(employee_email)]
        if status and status.lower() != "all":
            sql += " AND status = ?"
            params.append(_validate_choice(status, STATUSES, "status"))
        sql += " ORDER BY created_at DESC, id DESC"
        cursor = self._conn.execute(sql, params)
        return [_row_to_dict(cursor, row) for row in cursor.fetchall()]

    def search_employees(self, department: str) -> list[dict]:
        cursor = self._conn.execute(
            f"SELECT {_EMPLOYEE_COLS} FROM employees WHERE LOWER(department) LIKE ? ORDER BY full_name",
            (f"%{department.strip().lower()}%",),
        )
        return [_row_to_dict(cursor, row) for row in cursor.fetchall()]

    def get_policy_acknowledgements(self, email: str) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT policy_slug, acknowledged_on FROM policy_acknowledgements "
            "WHERE employee_email = ? ORDER BY acknowledged_on DESC",
            (_validate_email(email),),
        )
        return [_row_to_dict(cursor, row) for row in cursor.fetchall()]

    # --- writes ------------------------------------------------------------
    def create_ticket(self, employee_email: str, title: str, category: str,
                      priority: str, description: str) -> dict:
        email = _validate_email(employee_email)
        if not self.get_employee(email):
            raise BackendError(f"no employee record for {email}")
        clean_title = (title or "").strip()
        if not 3 <= len(clean_title) <= 200:
            raise BackendError("title must be between 3 and 200 characters")
        payload = (
            email,
            clean_title,
            _validate_choice(category, CATEGORIES, "category"),
            _validate_choice(priority or "normal", PRIORITIES, "priority"),
            (description or "").strip()[:2000],
        )
        cursor = self._conn.execute(
            "INSERT INTO tickets (employee_email, title, category, priority, description) "
            "VALUES (?,?,?,?,?)",
            payload,
        )
        self._conn.commit()
        row = self._conn.execute(
            f"SELECT {_TICKET_COLS} FROM tickets WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return dict(row)

    def update_ticket_status(self, ticket_id: int, status: str) -> dict | None:
        clean_status = _validate_choice(status, STATUSES, "status")
        cursor = self._conn.execute(
            "UPDATE tickets SET status = ? WHERE id = ?", (clean_status, int(ticket_id))
        )
        self._conn.commit()
        if cursor.rowcount == 0:
            return None
        row = self._conn.execute(
            f"SELECT {_TICKET_COLS} FROM tickets WHERE id = ?", (int(ticket_id),)
        ).fetchone()
        return dict(row)


class PostgresBackend:
    label = "postgres"

    def __init__(self, dsn: str) -> None:
        import psycopg2
        from psycopg2.extras import RealDictCursor

        self._cursor_factory = RealDictCursor
        self._conn = psycopg2.connect(dsn, connect_timeout=5)
        self._conn.autocommit = True

    def _fetch(self, sql: str, params: tuple) -> list[dict]:
        with self._conn.cursor(cursor_factory=self._cursor_factory) as cursor:
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()] if cursor.description else []

    def get_employee(self, email: str) -> dict | None:
        rows = self._fetch(f"SELECT {_EMPLOYEE_COLS} FROM employees WHERE email = %s",
                           (_validate_email(email),))
        return rows[0] if rows else None

    def list_assets(self, email: str) -> list[dict]:
        return self._fetch(
            "SELECT asset_tag, kind, model, issued_on FROM assets WHERE assigned_email = %s "
            "ORDER BY issued_on DESC", (_validate_email(email),))

    def list_tickets(self, employee_email: str, status: str | None = None) -> list[dict]:
        sql = f"SELECT {_TICKET_COLS} FROM tickets WHERE employee_email = %s"
        params: list[Any] = [_validate_email(employee_email)]
        if status and status.lower() != "all":
            sql += " AND status = %s"
            params.append(_validate_choice(status, STATUSES, "status"))
        sql += " ORDER BY created_at DESC, id DESC"
        return self._fetch(sql, tuple(params))

    def search_employees(self, department: str) -> list[dict]:
        return self._fetch(
            f"SELECT {_EMPLOYEE_COLS} FROM employees WHERE LOWER(department) LIKE %s ORDER BY full_name",
            (f"%{department.strip().lower()}%",))

    def get_policy_acknowledgements(self, email: str) -> list[dict]:
        return self._fetch(
            "SELECT policy_slug, acknowledged_on FROM policy_acknowledgements "
            "WHERE employee_email = %s ORDER BY acknowledged_on DESC", (_validate_email(email),))

    def create_ticket(self, employee_email: str, title: str, category: str,
                      priority: str, description: str) -> dict:
        email = _validate_email(employee_email)
        if not self.get_employee(email):
            raise BackendError(f"no employee record for {email}")
        clean_title = (title or "").strip()
        if not 3 <= len(clean_title) <= 200:
            raise BackendError("title must be between 3 and 200 characters")
        rows = self._fetch(
            f"INSERT INTO tickets (employee_email, title, category, priority, description) "
            f"VALUES (%s,%s,%s,%s,%s) RETURNING {_TICKET_COLS}",
            (email, clean_title, _validate_choice(category, CATEGORIES, "category"),
             _validate_choice(priority or "normal", PRIORITIES, "priority"),
             (description or "").strip()[:2000]))
        return rows[0]

    def update_ticket_status(self, ticket_id: int, status: str) -> dict | None:
        rows = self._fetch(
            f"UPDATE tickets SET status = %s WHERE id = %s RETURNING {_TICKET_COLS}",
            (_validate_choice(status, STATUSES, "status"), int(ticket_id)))
        return rows[0] if rows else None


def build_backend(db_url: str | None = None) -> Backend:
    db_url = db_url if db_url is not None else os.environ.get("HELPDESK_DB_URL")
    if db_url:
        try:
            backend = PostgresBackend(db_url)
            log.info("MCP server using Postgres")
            return backend
        except Exception as exc:  # noqa: BLE001 - any connect failure means fallback
            log.warning("Postgres unavailable (%s); falling back to SQLite", exc)
    log.info("MCP server using the SQLite fallback")
    return SQLiteBackend()
