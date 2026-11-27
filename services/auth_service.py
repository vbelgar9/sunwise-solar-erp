"""Authentication use cases and password policy."""

from __future__ import annotations

import bcrypt

from models.user import User
from repositories.user_repo import UserRepository


class AuthenticationError(Exception):
    """Raised for an invalid or unavailable login."""


class AuthService:
    """Application service coordinating password verification and audit logs."""

    def __init__(self, user_repository: UserRepository | None = None) -> None:
        self.user_repository = user_repository or UserRepository()

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password using bcrypt's generated salt."""

        if not password:
            raise ValueError("Password cannot be empty")
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def _verify_password(password: str, password_hash: str) -> bool:
        try:
            return bcrypt.checkpw(
                password.encode("utf-8"),
                password_hash.encode("utf-8"),
            )
        except (ValueError, TypeError):
            # This also handles the current first-run placeholder hash without
            # exposing an implementation error to the login screen.
            return False

    def login(self, username: str, password: str) -> User:
        """Authenticate a user, recording both success and failure."""

        normalized_username = username.strip()
        record = self.user_repository.find_by_username(normalized_username)

        if record is None:
            self.user_repository.record_login_attempt(
                normalized_username,
                None,
                False,
                "INVALID_CREDENTIALS",
            )
            raise AuthenticationError("Invalid username or password")

        user, password_hash = record
        valid_password = self._verify_password(password, password_hash)
        if not user.is_active or not valid_password:
            reason = "INACTIVE_USER" if not user.is_active else "INVALID_CREDENTIALS"
            self.user_repository.record_login_attempt(
                normalized_username,
                user.id,
                False,
                reason,
            )
            raise AuthenticationError("Invalid username or password")

        self.user_repository.record_login_attempt(
            normalized_username,
            user.id,
            True,
        )
        return user

    def logout(self, user: User | None) -> None:
        """Audit a logout when a user session exists."""

        if user is not None:
            self.user_repository.record_logout(user)

