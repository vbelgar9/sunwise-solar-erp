"""Fluent Widgets login screen."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import QFormLayout, QFrame, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CheckBox,
    LineEdit,
    PasswordLineEdit,
    PrimaryPushButton,
    SubtitleLabel,
    StrongBodyLabel,
)

from models.user import User
from services.auth_service import AuthService, AuthenticationError


class LoginView(QWidget):
    """Login form that delegates all authentication decisions to AuthService."""

    authenticated = Signal(object)

    def __init__(
        self,
        auth_service: AuthService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.auth_service = auth_service or AuthService()
        self._settings = QSettings(
            QSettings.Format.IniFormat,
            QSettings.Scope.UserScope,
            "Sunwise Solar Philippines",
            "Sunwise ERP",
        )

        self.setWindowTitle("Sunwise Solar ERP - Login")
        self.setMinimumWidth(420)
        self._build_ui()
        self._restore_remembered_username()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(32, 28, 32, 28)
        root_layout.setSpacing(12)

        title = SubtitleLabel("Sunwise Solar Philippines")
        subtitle = BodyLabel("Inventory & Project Material Management")
        subtitle.setTextColor("#1B5E20", "#FBC02D")
        root_layout.addWidget(title)
        root_layout.addWidget(subtitle)

        card = QFrame(self)
        card.setObjectName("loginCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 20, 20, 20)

        card_layout.addWidget(StrongBodyLabel("Sign in"))

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setVerticalSpacing(12)

        self.username_edit = LineEdit(self)
        self.username_edit.setPlaceholderText("Username")
        self.username_edit.setClearButtonEnabled(True)

        self.password_edit = PasswordLineEdit(self)
        self.password_edit.setPlaceholderText("Password")

        form.addRow("Username", self.username_edit)
        form.addRow("Password", self.password_edit)
        card_layout.addLayout(form)

        self.remember_me = CheckBox("Remember Me", self)
        card_layout.addWidget(self.remember_me)

        self.error_label = BodyLabel(self)
        self.error_label.setTextColor("#B71C1C", "#FFCDD2")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        card_layout.addWidget(self.error_label)

        self.login_button = PrimaryPushButton("Login", self)
        self.login_button.clicked.connect(self._handle_login)
        self.password_edit.returnPressed.connect(self._handle_login)
        card_layout.addWidget(self.login_button)

        root_layout.addWidget(card)
        root_layout.addStretch(1)

    def _restore_remembered_username(self) -> None:
        username = self._settings.value("authentication/remembered_username", "")
        if username:
            self.username_edit.setText(str(username))
            self.remember_me.setChecked(True)
            self.password_edit.setFocus()
        else:
            self.username_edit.setFocus()

    def _save_remember_preference(self, username: str) -> None:
        if self.remember_me.isChecked():
            # Only the username is stored. Passwords, password hashes, and
            # bearer tokens are never written to QSettings.
            self._settings.setValue("authentication/remembered_username", username)
        else:
            self._settings.remove("authentication/remembered_username")
        self._settings.sync()

    def _handle_login(self) -> None:
        username = self.username_edit.text().strip()
        password = self.password_edit.text()
        self.error_label.hide()

        if not username or not password:
            self._show_error("Enter both username and password.")
            return

        self.login_button.setEnabled(False)
        try:
            user = self.auth_service.login(username, password)
        except AuthenticationError as error:
            self._show_error(str(error))
            self.password_edit.clear()
        except Exception:
            # Keep database/provider details out of the login UI. The service
            # or application logger can record the underlying exception.
            self._show_error("Unable to sign in. Please contact the administrator.")
            self.password_edit.clear()
        else:
            self._save_remember_preference(username)
            self.authenticated.emit(user)
        finally:
            self.login_button.setEnabled(True)

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    def logout(self, user: User | None) -> None:
        """Audit logout while leaving the remembered username preference intact."""

        self.auth_service.logout(user)

