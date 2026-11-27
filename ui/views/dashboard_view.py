"""Sunwise Solar ERP dashboard view."""

from __future__ import annotations

from typing import Callable

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FluentIcon as FIF,
    PrimaryPushButton,
    PushButton,
    StrongBodyLabel,
    SubtitleLabel,
)

from config.settings import THEME
from models.user import User
from services.dashboard_service import DashboardService, DashboardSnapshot


class KpiCard(QFrame):
    """Compact branded metric card."""

    def __init__(self, title: str, accent: str = THEME.green, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("kpiCard")
        self.setMinimumHeight(112)
        self.setStyleSheet(
            f"#kpiCard {{ border-left: 4px solid {accent}; border-radius: 8px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)
        self.title_label = CaptionLabel(title, self)
        self.value_label = StrongBodyLabel("--", self)
        self.value_label.setStyleSheet(f"color: {accent}; font-size: 22px;")
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addStretch(1)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class ChartCard(QFrame):
    """Container for a matplotlib canvas and chart title."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dashboardCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 10)
        layout.setSpacing(6)
        layout.addWidget(StrongBodyLabel(title, self))
        self.canvas = FigureCanvas(Figure(figsize=(5, 3), tight_layout=True))
        self.canvas.setMinimumHeight(250)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.canvas, 1)


class DashboardView(QWidget):
    """Data-driven dashboard for the authenticated user."""

    open_module = Signal(str)
    refreshed = Signal(int)

    def __init__(
        self,
        user: User,
        dashboard_service: DashboardService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.user = user
        self.dashboard_service = dashboard_service or DashboardService()
        self._is_dark = False
        self._kpi_cards: dict[str, KpiCard] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setObjectName("dashboardScroll")
        scroll_area.viewport().setAutoFillBackground(False)
        outer.addWidget(scroll_area)

        content = QWidget()
        content.setObjectName("dashboardContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 22, 24, 24)
        content_layout.setSpacing(16)
        scroll_area.setWidget(content)

        header = QHBoxLayout()
        heading_box = QVBoxLayout()
        heading_box.setSpacing(2)
        heading_box.addWidget(SubtitleLabel("Dashboard", content))
        heading_box.addWidget(BodyLabel("Sunwise Solar Philippines operational overview", content))
        header.addLayout(heading_box)
        header.addStretch(1)
        refresh_button = PushButton("Refresh", content, FIF.SYNC)
        refresh_button.clicked.connect(self.refresh)
        header.addWidget(refresh_button)
        content_layout.addLayout(header)

        kpi_grid = QGridLayout()
        kpi_grid.setHorizontalSpacing(12)
        kpi_grid.setVerticalSpacing(12)
        kpis = (
            ("inventory_value", "Total Inventory Value", THEME.green),
            ("sku_count", "Total SKU Count", THEME.green),
            ("available_units", "Available Stock Units", THEME.green),
            ("low_stock_alerts", "Low Stock Alerts", THEME.yellow),
            ("out_of_stock_items", "Out of Stock Items", "#C62828"),
            ("active_projects", "Active Projects", THEME.green),
            ("pending_approvals", "Pending Approvals", THEME.yellow),
        )
        for index, (key, title, accent) in enumerate(kpis):
            card = KpiCard(title, accent, content)
            self._kpi_cards[key] = card
            kpi_grid.addWidget(card, index // 4, index % 4)
        content_layout.addLayout(kpi_grid)

        charts_layout = QHBoxLayout()
        charts_layout.setSpacing(16)
        self.stock_chart = ChartCard("Available Stock by Category", content)
        self.project_chart = ChartCard("Projects by Status", content)
        charts_layout.addWidget(self.stock_chart, 1)
        charts_layout.addWidget(self.project_chart, 1)
        content_layout.addLayout(charts_layout)

        lower_layout = QHBoxLayout()
        lower_layout.setSpacing(16)
        lower_layout.addWidget(self._build_activity_card(content), 1)
        lower_layout.addWidget(self._build_quick_actions_card(content), 1)
        content_layout.addLayout(lower_layout)

        self.set_theme(False)

    def set_theme(self, dark: bool) -> None:
        """Refresh dashboard list and matplotlib colors for the active theme."""
        self._is_dark = dark
        self.activity_list.setStyleSheet(
            "QListWidget { border: 0; background: transparent; }"
            "QListWidget::item { padding: 8px 4px; border-bottom: 1px solid "
            f"{'#334155' if dark else '#E8EFE8'}; color: {'#F8FAFC' if dark else '#1E293B'}; }}"
        )
        self._style_existing_charts()

    def _build_activity_card(self, parent: QWidget) -> QFrame:
        card = QFrame(parent)
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addWidget(StrongBodyLabel("Recent Activity", card))
        self.activity_list = QListWidget(card)
        self.activity_list.setMinimumHeight(205)
        layout.addWidget(self.activity_list)
        return card

    def _build_quick_actions_card(self, parent: QWidget) -> QFrame:
        card = QFrame(parent)
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(StrongBodyLabel("Quick Actions", card))
        actions: tuple[tuple[str, str, object], ...] = (
            ("New Purchase Order", "purchase_orders", FIF.ADD),
            ("Allocate Project Materials", "allocations", FIF.TAG),
            ("Review Approvals", "approvals", FIF.CHECKBOX),
            ("View Inventory", "inventory", FIF.LIBRARY),
        )
        for label, key, icon in actions:
            button = PrimaryPushButton(label, card, icon)
            button.setMinimumHeight(38)
            button.clicked.connect(lambda checked=False, module=key: self.open_module.emit(module))
            # Staff can still use the dashboard; the main window's role-filtered
            # navigation remains the authoritative visibility boundary.
            if key == "approvals" and self.user.role.value != "SUPER_ADMIN":
                button.setVisible(False)
            layout.addWidget(button)
        layout.addStretch(1)
        return card

    def refresh(self) -> None:
        """Reload dashboard data through the service layer."""

        snapshot = self.dashboard_service.load_dashboard(self.user.id)
        self._update_kpis(snapshot)
        self._draw_stock_chart(snapshot)
        self._draw_project_chart(snapshot)
        self._update_activity(snapshot)
        self.refreshed.emit(snapshot.kpis.unread_notifications)

    def _update_kpis(self, snapshot: DashboardSnapshot) -> None:
        values = {
            "inventory_value": f"₱{snapshot.kpis.inventory_value:,.2f}",
            "sku_count": f"{snapshot.kpis.sku_count:,}",
            "available_units": f"{snapshot.kpis.available_units:,}",
            "low_stock_alerts": f"{snapshot.kpis.low_stock_alerts:,}",
            "out_of_stock_items": f"{snapshot.kpis.out_of_stock_items:,}",
            "active_projects": f"{snapshot.kpis.active_projects:,}",
            "pending_approvals": f"{snapshot.kpis.pending_approvals:,}",
        }
        for key, value in values.items():
            self._kpi_cards[key].set_value(value)

    def _draw_stock_chart(self, snapshot: DashboardSnapshot) -> None:
        figure = self.stock_chart.canvas.figure
        figure.clear()
        axes = figure.add_subplot(111)
        self._style_axes(figure, axes)
        labels = [row[0] for row in snapshot.stock_by_category]
        values = [row[1] for row in snapshot.stock_by_category]
        if labels:
            axes.barh(labels[::-1], values[::-1], color=THEME.green)
            axes.set_xlabel("Available units")
            axes.grid(axis="x", alpha=0.2)
        else:
            axes.text(0.5, 0.5, "No stock data", ha="center", va="center", color=self._chart_text())
            axes.set_axis_off()
        figure.tight_layout()
        self.stock_chart.canvas.draw_idle()

    def _draw_project_chart(self, snapshot: DashboardSnapshot) -> None:
        figure = self.project_chart.canvas.figure
        figure.clear()
        axes = figure.add_subplot(111)
        self._style_axes(figure, axes)
        labels = [row[0].replace("_", " ").title() for row in snapshot.project_statuses]
        values = [row[1] for row in snapshot.project_statuses]
        if labels:
            axes.pie(
                values,
                labels=labels,
                autopct="%1.0f%%",
                startangle=90,
                colors=[THEME.green, THEME.yellow, "#81C784", "#A5D6A7", "#C8E6C9"],
                wedgeprops={"linewidth": 1, "edgecolor": self._chart_surface()},
            )
            for text in axes.texts:
                text.set_color(self._chart_text())
            axes.axis("equal")
        else:
            axes.text(0.5, 0.5, "No project data", ha="center", va="center", color=self._chart_text())
            axes.set_axis_off()
        figure.tight_layout()
        self.project_chart.canvas.draw_idle()

    def _update_activity(self, snapshot: DashboardSnapshot) -> None:
        self.activity_list.clear()
        if not snapshot.recent_activity:
            self.activity_list.addItem(QListWidgetItem("No recent activity"))
            return
        for activity in snapshot.recent_activity:
            action = str(activity.get("action", "Activity")).replace("_", " ").title()
            entity = str(activity.get("entity_type", "Record")).replace("_", " ").title()
            actor = str(activity.get("actor", "System"))
            timestamp = str(activity.get("created_at", ""))
            item = QListWidgetItem(f"{action} · {entity}  |  {actor}\n{timestamp}")
            item.setToolTip(f"{action} on {entity} by {actor} at {timestamp}")
            self.activity_list.addItem(item)

    def _chart_text(self) -> str:
        return "#F8FAFC" if self._is_dark else "#1E293B"

    def _chart_surface(self) -> str:
        return "#1E293B" if self._is_dark else "#FFFFFF"

    def _style_axes(self, figure: Figure, axes) -> None:
        text = self._chart_text()
        figure.patch.set_facecolor(self._chart_surface())
        axes.set_facecolor(self._chart_surface())
        axes.tick_params(colors=text, labelcolor=text)
        axes.xaxis.label.set_color(text)
        axes.yaxis.label.set_color(text)
        for spine in axes.spines.values():
            spine.set_color("#64748B" if self._is_dark else "#CBD5E1")

    def _style_existing_charts(self) -> None:
        for card in (getattr(self, "stock_chart", None), getattr(self, "project_chart", None)):
            if card is None:
                continue
            figure = card.canvas.figure
            figure.patch.set_facecolor(self._chart_surface())
            for axes in figure.axes:
                self._style_axes(figure, axes)
                for text in axes.texts:
                    text.set_color(self._chart_text())
            card.canvas.draw_idle()
