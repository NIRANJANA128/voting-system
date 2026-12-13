"""Database connection, transaction management, and parameterized query helpers.

Uses PyMySQL against MySQL 8.0 in normal operation (`DB_BACKEND=mysql`).
Includes a lightweight SQLite compatibility adapter (`DB_BACKEND=sqlite`) strictly
for automated unit/integration test execution when a local MySQL daemon is not
configured in CI or test environments.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

import pymysql
import pymysql.cursors
from flask import current_app, g


class DuplicateEntryError(Exception):
    """Raised when a database UNIQUE constraint is violated."""


class DatabaseConstraintError(Exception):
    """Raised when a foreign key, check, or other database constraint fails."""


def _convert_mysql_value(value: Any) -> Any:
    """Normalize datetime strings returned by SQLite into datetime objects."""
    if isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(\.\d+)?", value
    ):
        cleaned = value.replace("T", " ").split(".")[0]
        try:
            return datetime.strptime(cleaned, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return value
    return value


class _SQLiteDictCursor:
    """Thin adapter exposing PyMySQL DictCursor semantics over sqlite3."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._cursor = conn.cursor()
        self.lastrowid: int | None = None
        self.rowcount: int = 0

    @staticmethod
    def _translate_sql(sql: str) -> str:
        # Replace MySQL %s placeholders with SQLite ? placeholders
        translated = sql.replace("%s", "?")
        # Strip MySQL-only row lock clause for SQLite tests
        translated = re.sub(r"\bFOR\s+UPDATE\b", "", translated, flags=re.IGNORECASE)
        # Translate MySQL NOW() to SQLite CURRENT_TIMESTAMP / datetime('now', 'localtime')
        translated = re.sub(
            r"\bNOW\(\)", "datetime('now', 'localtime')", translated, flags=re.IGNORECASE
        )
        return translated

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
        translated = self._translate_sql(sql)
        norm_params = tuple(
            p.strftime("%Y-%m-%d %H:%M:%S") if isinstance(p, datetime) else p
            for p in params
        )
        self._cursor.execute(translated, norm_params)
        self.lastrowid = self._cursor.lastrowid
        self.rowcount = self._cursor.rowcount
        return self.rowcount

    def _row_to_dict(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {key: _convert_mysql_value(row[key]) for key in row.keys()}

    def fetchone(self) -> dict[str, Any] | None:
        return self._row_to_dict(self._cursor.fetchone())

    def fetchall(self) -> list[dict[str, Any]]:
        return [self._row_to_dict(row) for row in self._cursor.fetchall() if row is not None]

    def close(self) -> None:
        self._cursor.close()


class _SQLiteConnectionWrapper:
    """Wrapper around sqlite3.Connection providing PyMySQL-compatible interface."""

    def __init__(self, path: str) -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")

    def cursor(self) -> _SQLiteDictCursor:
        return _SQLiteDictCursor(self._conn)

    def begin(self) -> None:
        if not self._conn.in_transaction:
            self._conn.execute("BEGIN IMMEDIATE")

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def create_connection(cfg: Any | None = None) -> Any:
    """Create a new database connection from Flask config or Config class."""
    config = cfg or current_app.config
    backend = (
        config.get("DB_BACKEND", "mysql")
        if isinstance(config, dict)
        else getattr(config, "DB_BACKEND", "mysql")
    )
    if backend == "sqlite":
        sqlite_path = (
            config.get("SQLITE_PATH", ":memory:")
            if isinstance(config, dict)
            else getattr(config, "SQLITE_PATH", ":memory:")
        )
        return _SQLiteConnectionWrapper(sqlite_path)

    get_val = (
        (lambda k, d=None: config.get(k, d))
        if isinstance(config, dict)
        else (lambda k, d=None: getattr(config, k, d))
    )
    return pymysql.connect(
        host=get_val("DB_HOST", "127.0.0.1"),
        port=int(get_val("DB_PORT", 3306)),
        user=get_val("DB_USER", "root"),
        password=get_val("DB_PASSWORD", ""),
        database=get_val("DB_NAME", "securevote_db"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def get_db() -> Any:
    """Return the per-request database connection stored on `flask.g`."""
    if "db_conn" not in g:
        shared_sqlite = current_app.config.get("_SHARED_TEST_DB_CONN")
        if shared_sqlite is not None:
            g.db_conn = shared_sqlite
            g.db_owned = False
        else:
            g.db_conn = create_connection(current_app.config)
            g.db_owned = True
    return g.db_conn


def close_db(_exception: BaseException | None = None) -> None:
    """Close request-scoped database connection if owned by the request."""
    conn = g.pop("db_conn", None)
    owned = g.pop("db_owned", True)
    if conn is not None and owned:
        conn.close()


def _translate_db_error(exc: Exception) -> Exception:
    if isinstance(exc, pymysql.err.IntegrityError):
        code = exc.args[0] if exc.args else None
        if code == 1062:
            return DuplicateEntryError(str(exc))
        return DatabaseConstraintError(str(exc))
    if isinstance(exc, sqlite3.IntegrityError):
        msg = str(exc).lower()
        if "unique" in msg:
            return DuplicateEntryError(str(exc))
        return DatabaseConstraintError(str(exc))
    return exc


@contextmanager
def transaction() -> Iterator[Any]:
    """Run multiple SQL statements atomically inside a single DB transaction."""
    conn = get_db()
    cursor = conn.cursor()
    try:
        if hasattr(conn, "begin"):
            conn.begin()
        yield cursor
        conn.commit()
    except Exception as exc:
        conn.rollback()
        translated = _translate_db_error(exc)
        if translated is not exc:
            raise translated from exc
        raise
    finally:
        cursor.close()


def query_one(sql: str, params: tuple[Any, ...] | list[Any] = ()) -> dict[str, Any] | None:
    """Execute a parameterized SELECT query and return a single row dict or None."""
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute(sql, params)
        return cursor.fetchone()
    finally:
        cursor.close()


def query_all(sql: str, params: tuple[Any, ...] | list[Any] = ()) -> list[dict[str, Any]]:
    """Execute a parameterized SELECT query and return all matching row dicts."""
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        cursor.close()


def execute(sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
    """Execute an INSERT/UPDATE/DELETE statement in a committed transaction."""
    with transaction() as cursor:
        cursor.execute(sql, params)
        return cursor.lastrowid or cursor.rowcount


def init_sqlite_schema(conn: _SQLiteConnectionWrapper) -> None:
    """Create all 7 SecureVote tables in SQLite for automated testing."""
    ddl_statements = [
        """
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS voters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            voter_id TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            phone_number TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_eligible INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS elections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            voting_instructions TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 0,
            created_by INTEGER NULL REFERENCES admins(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            CHECK (end_date > start_date)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_code TEXT NOT NULL,
            election_id INTEGER NOT NULL REFERENCES elections(id) ON DELETE CASCADE,
            full_name TEXT NOT NULL,
            party_name TEXT NULL,
            description TEXT NOT NULL,
            profile_image TEXT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            UNIQUE (election_id, candidate_code)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            election_id INTEGER NOT NULL REFERENCES elections(id) ON DELETE CASCADE,
            candidate_id INTEGER NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
            cast_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS vote_receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            election_id INTEGER NOT NULL REFERENCES elections(id) ON DELETE CASCADE,
            voter_id INTEGER NOT NULL REFERENCES voters(id) ON DELETE CASCADE,
            reference_number TEXT NOT NULL UNIQUE,
            submitted_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            UNIQUE (election_id, voter_id)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            election_id INTEGER NULL REFERENCES elections(id) ON DELETE SET NULL,
            voter_id INTEGER NULL REFERENCES voters(id) ON DELETE SET NULL,
            recipient_email TEXT NOT NULL,
            notification_type TEXT NOT NULL CHECK (notification_type IN ('INVITATION', 'VOTE_CONFIRMATION')),
            subject TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'SENT' CHECK (status IN ('SENT', 'FAILED', 'SUPPRESSED')),
            error_message TEXT NULL,
            sent_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );
        """,
    ]
    cur = conn._conn.cursor()
    for stmt in ddl_statements:
        cur.execute(stmt)
    conn._conn.commit()
    cur.close()
