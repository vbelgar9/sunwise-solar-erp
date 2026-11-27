"""SQLite persistence operations used by the authentication service."""

from __future__ import annotations

import json
import platform
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import DATABASE_PATH
from models.user import User


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class UserRepository:
    """Repository for users and authentication-related audit records.

    A fresh connection is used per operation. This keeps the repository safe
    for a desktop application where UI actions may be triggered at different
    times, and every connection enables SQLite foreign keys explicitly.
    """

    def __init__(self, database_path: Path = DATABASE_PATH) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def find_by_username(self, username: str) -> tuple[User, str] | None:
        """Return the user and bcrypt hash for a case-insensitive username."""

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT u.id, u.username, u.password_hash, u.full_name, u.email,
                       u.is_active, u.must_change_password, r.name AS role_name
                FROM users AS u
                JOIN roles AS r ON r.id = u.role_id
                WHERE u.username = ? COLLATE NOCASE
                LIMIT 1
                """,
                (username.strip(),),
            ).fetchone()

        if row is None:
            return None
        return User.from_row(row), str(row["password_hash"])

    def record_login_attempt(
        self,
        username: str,
        user_id: int | None,
        success: bool,
        failure_reason: str | None = None,
    ) -> None:
        """Persist a successful or failed login attempt."""

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO login_history
                    (user_id, username, login_at, success, failure_reason, machine_name)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    username.strip(),
                    _utc_now(),
                    int(success),
                    failure_reason,
                    platform.node(),
                ),
            )
            connection.execute(
                """
                INSERT INTO audit_logs
                    (user_id, action, entity_type, entity_id, new_values, ip_or_machine, created_at)
                VALUES (?, ?, 'AUTHENTICATION', ?, ?, ?, ?)
                """,
                (
                    user_id,
                    "LOGIN_SUCCESS" if success else "LOGIN_FAILED",
                    user_id,
                    json.dumps({"username": username.strip(), "reason": failure_reason}),
                    platform.node(),
                    _utc_now(),
                ),
            )

    def record_logout(self, user: User) -> None:
        """Record logout in the immutable audit trail."""

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO audit_logs
                    (user_id, action, entity_type, entity_id, new_values, ip_or_machine, created_at)
                VALUES (?, 'LOGOUT', 'AUTHENTICATION', ?, ?, ?, ?)
                """,
                (
                    user.id,
                    user.id,
                    json.dumps({"username": user.username}),
                    platform.node(),
                    _utc_now(),
                ),
            )

