"""Reusable visual configuration for Sunwise data tables."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QTableWidget


def style_table(table: QTableWidget) -> QTableWidget:
    """Apply consistent, readable headers and column sizing to a table.

    Every column is content-sized so header text is not clipped. The minimum
    width prevents short columns such as Status from collapsing, while the
    horizontal scrollbar handles wide operational tables on smaller screens.
    """
    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setStretchLastSection(False)
    header.setMinimumSectionSize(110)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    table.resizeColumnsToContents()
    for column in range(table.columnCount()):
        if header.sectionSize(column) < 110:
            header.resizeSection(column, 110)
    return table
