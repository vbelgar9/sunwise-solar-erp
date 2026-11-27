"""Main authenticated window for Sunwise Solar Philippines ERP."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QSize
from qfluentwidgets import (
    BodyLabel,
    FluentIcon as FIF,
    InfoBadge,
    PrimaryPushButton,
    PushButton,
    StrongBodyLabel,
    SubtitleLabel,
    SwitchButton,
    ToolButton,
    setTheme,
    setThemeColor,
    Theme,
)

from config.settings import THEME
from models.user import User, UserRole
from services.auth_service import AuthService
from services.dashboard_service import DashboardService
from services.inventory_service import InventoryService
from services.purchase_order_service import PurchaseOrderService
from services.supplier_service import SupplierService
from services.project_allocation_service import ProjectAllocationService
from services.approval_service import ApprovalService
from services.scheduling_service import SchedulingService
from services.reporting_service import ReportingService
from services.audit_service import AuditService
from services.backup_service import BackupService
from ui.views.dashboard_view import DashboardView
from ui.views.inventory_view import InventoryView
from ui.views.purchase_order_view import PurchaseOrderView
from ui.views.supplier_view import SupplierView
from ui.views.project_allocation_view import ProjectAllocationView
from ui.views.approval_queue_view import ApprovalQueueView
from ui.views.scheduling_view import SchedulingView
from ui.views.reporting_view import ReportingView
from ui.views.audit_view import AuditView
from ui.views.backup_view import BackupView
from ui.theme import build_sunwise_qss


@dataclass(frozen=True, slots=True)
class NavigationItem:
    key: str
    label: str
    icon: object
    roles: frozenset[UserRole]


ALL_ROLES = frozenset({UserRole.SUPER_ADMIN, UserRole.INVENTORY_STAFF})
ADMIN_ONLY = frozenset({UserRole.SUPER_ADMIN})

NAVIGATION_ITEMS = (
    NavigationItem("dashboard", "Dashboard", FIF.HOME, ALL_ROLES),
    NavigationItem("inventory", "Inventory", FIF.LIBRARY, ALL_ROLES),
    NavigationItem("suppliers", "Suppliers", FIF.PEOPLE, ALL_ROLES),
    NavigationItem("purchase_orders", "Purchase Orders", FIF.DOCUMENT, ALL_ROLES),
    NavigationItem("projects", "Projects", FIF.FOLDER, ALL_ROLES),
    NavigationItem("allocations", "Material Allocations", FIF.TAG, ALL_ROLES),
    NavigationItem("approvals", "Approvals", FIF.CHECKBOX, ADMIN_ONLY),
    NavigationItem("scheduling", "Installation Scheduling", FIF.CALENDAR, ALL_ROLES),
    NavigationItem("reports", "Reports", FIF.DOCUMENT, ALL_ROLES),
    NavigationItem("audit", "Audit Trail", FIF.SEARCH, ADMIN_ONLY),
    NavigationItem("backup_restore", "Backup & Restore", FIF.SAVE, ADMIN_ONLY),
)


class NavigationButton(QPushButton):
    """Sidebar button with an explicit icon/text row.

    Using child widgets instead of QPushButton's native icon placement keeps
    the icon and label separated at every width, including the collapsed
    76-pixel sidebar state.
    """

    def __init__(self, label: str, icon, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("navigationButton")
        self.setToolTip(label)
        self.setMinimumHeight(40)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._label = label
        self._icon = icon
        self.icon_label = QLabel(self)
        self.icon_label.setObjectName("navIcon")
        self.icon_label.setFixedSize(20, 20)
        self.icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.text_label = QLabel(label, self)
        self.text_label.setObjectName("navText")
        self.text_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.text_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(16, 0, 12, 0)
        self._layout.setSpacing(12)
        self._layout.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._layout.addWidget(self.text_label, 1, Qt.AlignmentFlag.AlignVCenter)
        self.setProperty("active", False)
        self.set_collapsed(False)
        self.set_theme(False)

    def set_collapsed(self, collapsed: bool) -> None:
        self.text_label.setVisible(not collapsed)
        self._layout.setContentsMargins(0 if collapsed else 16, 0, 0 if collapsed else 12, 0)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignCenter if collapsed else Qt.AlignmentFlag.AlignVCenter)
        self.setProperty("collapsed", collapsed)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_theme(self, dark: bool) -> None:
        color = QColor("#FFFFFF" if self.property("active") else ("#F8FAFC" if dark else "#1E293B"))
        self.icon_label.setPixmap(self._icon.icon(color=color).pixmap(QSize(20, 20)))


class PlaceholderPage(QFrame):
    """Temporary page shell used until an individual module is implemented."""

    def __init__(self, title: str, description: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("placeholderPage")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 30)
        layout.setSpacing(10)

        title_label = SubtitleLabel(title, self)
        description_label = BodyLabel(description, self)
        description_label.setWordWrap(True)
        layout.addWidget(title_label)
        layout.addWidget(description_label)
        layout.addStretch(1)


class MainWindow(QMainWindow):
    """Authenticated application shell with role-filtered navigation."""

    logout_requested = Signal()

    def __init__(
        self,
        user: User,
        auth_service: AuthService | None = None,
        dashboard_service: DashboardService | None = None,
        inventory_service: InventoryService | None = None,
        purchase_order_service: PurchaseOrderService | None = None,
        supplier_service: SupplierService | None = None,
        project_allocation_service: ProjectAllocationService | None = None,
        approval_service: ApprovalService | None = None,
        scheduling_service: SchedulingService | None = None,
        reporting_service: ReportingService | None = None,
        audit_service: AuditService | None = None,
        backup_service: BackupService | None = None,
        unread_notifications: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.user = user
        self.auth_service = auth_service or AuthService()
        self.dashboard_service = dashboard_service or DashboardService()
        self.inventory_service = inventory_service or InventoryService()
        self.purchase_order_service = purchase_order_service or PurchaseOrderService()
        self.supplier_service = supplier_service or SupplierService()
        self.project_allocation_service = project_allocation_service or ProjectAllocationService()
        self.approval_service = approval_service or ApprovalService()
        self.scheduling_service = scheduling_service or SchedulingService()
        self.reporting_service = reporting_service or ReportingService()
        self.audit_service = audit_service or AuditService()
        self.backup_service = backup_service or BackupService()
        self._sidebar_collapsed = False
        self._theme_is_dark = False
        self._navigation_buttons: list[tuple[NavigationButton, str]] = []
        self._pages: dict[str, QWidget] = {}

        setThemeColor(THEME.green)
        self.setWindowTitle("Sunwise Solar Philippines ERP")
        self.setMinimumSize(1100, 700)
        self.resize(1360, 820)
        self._build_ui(unread_notifications)
        self.showMaximized()

    def _build_ui(self, unread_notifications: int) -> None:
        root = QWidget(self)
        root.setObjectName("root")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = self._build_sidebar()
        root_layout.addWidget(self.sidebar)

        content = QWidget(root)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self._build_top_bar(unread_notifications))

        self.page_stack = QStackedWidget(content)
        self.page_stack.setObjectName("pageStack")
        content_layout.addWidget(self.page_stack, 1)
        root_layout.addWidget(content, 1)

        self._build_pages()
        self._apply_style()

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame(self)
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(244)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(14, 18, 14, 18)
        sidebar_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(4, 0, 4, 10)
        self.menu_button = ToolButton(FIF.MENU, sidebar)
        self.menu_button.setToolTip("Collapse navigation")
        self.menu_button.clicked.connect(self._toggle_sidebar)
        header.addWidget(self.menu_button)

        self.brand_label = StrongBodyLabel("SUNWISE", sidebar)
        self.brand_label.setObjectName("brandLabel")
        header.addWidget(self.brand_label)
        header.addStretch(1)
        sidebar_layout.addLayout(header)

        divider = QFrame(sidebar)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet(f"color: {THEME.yellow};")
        sidebar_layout.addWidget(divider)

        for item in NAVIGATION_ITEMS:
            if self.user.role not in item.roles:
                continue
            button = NavigationButton(item.label, item.icon, sidebar)
            button.clicked.connect(lambda checked=False, key=item.key: self._select_page(key))
            self._navigation_buttons.append((button, item.label))
            sidebar_layout.addWidget(button)

        sidebar_layout.addStretch(1)
        role_label = BodyLabel(self._role_display_name(), sidebar)
        role_label.setObjectName("roleLabel")
        role_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sidebar_layout.addWidget(role_label)
        self.role_label = role_label
        return sidebar

    def _build_top_bar(self, unread_notifications: int) -> QFrame:
        top_bar = QFrame(self)
        top_bar.setObjectName("topBar")
        top_bar.setFixedHeight(66)
        layout = QHBoxLayout(top_bar)
        layout.setContentsMargins(24, 10, 24, 10)
        layout.setSpacing(10)

        self.page_title = StrongBodyLabel("Dashboard", top_bar)
        layout.addWidget(self.page_title)
        layout.addStretch(1)

        notification_container = QWidget(top_bar)
        notification_layout = QHBoxLayout(notification_container)
        notification_layout.setContentsMargins(0, 0, 0, 0)
        notification_layout.setSpacing(0)
        self.notification_button = ToolButton(FIF.RINGER, notification_container)
        self.notification_button.setToolTip("Notifications")
        self.notification_button.clicked.connect(self._show_notifications)
        notification_layout.addWidget(self.notification_button)
        self.notification_badge = InfoBadge(str(unread_notifications), notification_container)
        self.notification_badge.setObjectName("notificationBadge")
        self.notification_badge.setVisible(unread_notifications > 0)
        notification_layout.addWidget(self.notification_badge, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(notification_container)

        self.theme_switch = SwitchButton("Dark mode", top_bar)
        self.theme_switch.setToolTip("Toggle light/dark theme")
        self.theme_switch.checkedChanged.connect(self._toggle_theme)
        layout.addWidget(self.theme_switch)

        self.profile_button = PushButton(self.user.full_name, top_bar, FIF.PEOPLE)
        self.profile_button.setToolTip("User profile and logout")
        self.profile_button.clicked.connect(self._show_profile_menu)
        layout.addWidget(self.profile_button)
        return top_bar

    def _build_pages(self) -> None:
        for item in NAVIGATION_ITEMS:
            if self.user.role not in item.roles:
                continue
            if item.key == "dashboard":
                page = DashboardView(self.user, self.dashboard_service, self.page_stack)
                page.open_module.connect(self._select_page)
                page.refreshed.connect(self.set_unread_notification_count)
            elif item.key == "inventory":
                page = InventoryView(self.user, self.inventory_service, self.page_stack)
            elif item.key == "suppliers":
                page = SupplierView(self.user, self.supplier_service, self.page_stack)
            elif item.key == "purchase_orders":
                page = PurchaseOrderView(self.user, self.purchase_order_service, self.page_stack)
            elif item.key == "allocations":
                page = ProjectAllocationView(self.user, self.project_allocation_service, self.page_stack)
            elif item.key == "approvals":
                page = ApprovalQueueView(self.user, self.approval_service, self.page_stack)
            elif item.key == "scheduling":
                page = SchedulingView(self.user, self.scheduling_service, self.page_stack)
            elif item.key == "reports":
                page = ReportingView(self.user, self.reporting_service, self.page_stack)
            elif item.key == "audit":
                page = AuditView(self.user, self.audit_service, self.page_stack)
            elif item.key == "backup_restore":
                page = BackupView(self.user, self.backup_service, self.page_stack)
            else:
                page = PlaceholderPage(
                    item.label,
                    f"The {item.label.lower()} module is ready to be connected to its service layer.",
                    self.page_stack,
                )
            self._pages[item.key] = page
            self.page_stack.addWidget(page)

        if self._navigation_buttons:
            first_label = self._navigation_buttons[0][1]
            first_key = next(
                item.key for item in NAVIGATION_ITEMS if item.label == first_label
            )
            self._select_page(first_key)

    def _select_page(self, key: str) -> None:
        page = self._pages.get(key)
        if page is None:
            return
        self.page_stack.setCurrentWidget(page)
        item = next(item for item in NAVIGATION_ITEMS if item.key == key)
        self.page_title.setText(item.label)
        for button, label in self._navigation_buttons:
            button_key = next((nav.key for nav in NAVIGATION_ITEMS if nav.label == label), None)
            button.setProperty("active", button_key == key)
            button.set_theme(self._theme_is_dark)
            button.style().unpolish(button)
            button.style().polish(button)

    def _toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        width = 76 if self._sidebar_collapsed else 244
        if not self._sidebar_collapsed:
            self.brand_label.setVisible(True)
            self.role_label.setVisible(True)
            for button, label in self._navigation_buttons:
                button.set_collapsed(False)
        animation = QPropertyAnimation(self.sidebar, b"maximumWidth", self)
        animation.setDuration(220)
        animation.setStartValue(self.sidebar.width())
        animation.setEndValue(width)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.sidebar.setMinimumWidth(76)
        self.sidebar.setMaximumWidth(244)
        animation.finished.connect(lambda: (self.sidebar.setMinimumWidth(width), self.sidebar.setMaximumWidth(width)))
        animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self.brand_label.setVisible(not self._sidebar_collapsed)
        self.role_label.setVisible(not self._sidebar_collapsed)
        self.menu_button.setToolTip(
            "Expand navigation" if self._sidebar_collapsed else "Collapse navigation"
        )
        for button, _ in self._navigation_buttons:
            button.set_collapsed(self._sidebar_collapsed)

    def _toggle_theme(self, enabled: bool) -> None:
        self._theme_is_dark = enabled
        setTheme(Theme.DARK if enabled else Theme.LIGHT)
        for button, _ in self._navigation_buttons:
            button.set_theme(enabled)
        self._apply_style()

    def _apply_style(self) -> None:
        stylesheet = build_sunwise_qss(self._theme_is_dark)
        application = QApplication.instance()
        if application is not None:
            application.setStyleSheet(stylesheet)
        else:
            self.setStyleSheet(stylesheet)
        dashboard = self._pages.get("dashboard")
        if dashboard is not None and hasattr(dashboard, "set_theme"):
            dashboard.set_theme(self._theme_is_dark)

    def _show_notifications(self) -> None:
        self.notification_badge.setVisible(False)
        self.notification_button.setToolTip("Notifications - no unread notifications")

    def set_unread_notification_count(self, count: int) -> None:
        """Update the top-bar badge when the notification service refreshes."""

        count = max(0, int(count))
        self.notification_badge.setText(str(count))
        self.notification_badge.setVisible(count > 0)

    def _show_profile_menu(self) -> None:
        menu = QMenu(self)
        profile_action = QAction(
            f"{self.user.full_name} ({self._role_display_name()})",
            menu,
        )
        profile_action.setEnabled(False)
        menu.addAction(profile_action)
        menu.addSeparator()
        logout_action = QAction("Logout", menu)
        logout_action.triggered.connect(self._logout)
        menu.addAction(logout_action)
        menu.exec(self.profile_button.mapToGlobal(self.profile_button.rect().bottomLeft()))

    def _logout(self) -> None:
        self.auth_service.logout(self.user)
        self.logout_requested.emit()

    def _role_display_name(self) -> str:
        return "Super Administrator" if self.user.role == UserRole.SUPER_ADMIN else "Inventory Staff"
