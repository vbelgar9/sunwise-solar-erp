"""Sunwise Solar Philippines ERP application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication
from qfluentwidgets import Theme, setTheme, setThemeColor

from config.settings import THEME, ensure_app_directories
from database.init_db import initialize_database
from services.auth_service import AuthService
from ui.views.login_view import LoginView
from ui.views.main_window import MainWindow


class SunwiseApplication:
    """Owns the login/main-window transition for one desktop session."""

    def __init__(self, application: QApplication) -> None:
        self.application = application
        self.auth_service = AuthService()
        self.login_view: LoginView | None = None
        self.main_window: MainWindow | None = None

    def start(self) -> None:
        ensure_app_directories()
        initialize_database()
        setTheme(Theme.LIGHT)
        setThemeColor(THEME.green)
        self.show_login()

    def show_login(self) -> None:
        if self.main_window is not None:
            self.main_window.close()
            self.main_window.deleteLater()
            self.main_window = None

        self.login_view = LoginView(self.auth_service)
        self.login_view.authenticated.connect(self.show_main_window)
        self.login_view.show()

    def show_main_window(self, user: object) -> None:
        if self.login_view is not None:
            self.login_view.close()
            self.login_view.deleteLater()
            self.login_view = None

        self.main_window = MainWindow(user, self.auth_service)
        self.main_window.logout_requested.connect(self.show_login)
        self.main_window.show()


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("Sunwise Solar Philippines ERP")
    application.setOrganizationName("Sunwise Solar Philippines")
    controller = SunwiseApplication(application)
    controller.start()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
