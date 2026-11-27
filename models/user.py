"""Domain model for an authenticated Sunwise user."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Mapping


class UserRole(StrEnum):
    """Roles supported by the initial Sunwise ERP release."""

    SUPER_ADMIN = "SUPER_ADMIN"
    INVENTORY_STAFF = "INVENTORY_STAFF"


@dataclass(frozen=True, slots=True)
class User:
    """User data returned by the repository.

    The password hash is deliberately not included in this model. Password
    verification happens in the authentication service using the repository's
    private row data, so UI code cannot accidentally display or persist it.
    """

    id: int
    username: str
    full_name: str
    email: str | None
    role: UserRole
    is_active: bool
    must_change_password: bool

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "User":
        """Build a domain user from a SQLite row."""

        return cls(
            id=int(row["id"]),
            username=str(row["username"]),
            full_name=str(row["full_name"]),
            email=row["email"],
            role=UserRole(str(row["role_name"])),
            is_active=bool(row["is_active"]),
            must_change_password=bool(row["must_change_password"]),
        )
