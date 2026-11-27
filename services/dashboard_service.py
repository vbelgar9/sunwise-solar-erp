"""Dashboard use case and presentation-ready data structures."""

from __future__ import annotations

from dataclasses import dataclass

from repositories.dashboard_repo import DashboardKpis, DashboardRepository


@dataclass(frozen=True, slots=True)
class DashboardSnapshot:
    kpis: DashboardKpis
    stock_by_category: list[tuple[str, int]]
    project_statuses: list[tuple[str, int]]
    recent_activity: list[dict[str, str | int | None]]
    low_stock_items: list[dict[str, str | int]]


class DashboardService:
    """Coordinates the dashboard read model without exposing SQLite to the UI."""

    def __init__(self, repository: DashboardRepository | None = None) -> None:
        self.repository = repository or DashboardRepository()

    def load_dashboard(self, user_id: int | None = None) -> DashboardSnapshot:
        """Load all dashboard sections as one presentation snapshot."""

        return DashboardSnapshot(
            kpis=self.repository.get_kpis(user_id),
            stock_by_category=self.repository.get_stock_by_category(),
            project_statuses=self.repository.get_project_statuses(),
            recent_activity=self.repository.get_recent_activity(),
            low_stock_items=self.repository.get_low_stock_items(),
        )
