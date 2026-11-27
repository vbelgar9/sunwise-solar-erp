"""Shared dynamic Light/Dark QSS for the Sunwise desktop UI."""
from __future__ import annotations
from pathlib import Path

from config.settings import PROJECT_ROOT

QSS_PATH = PROJECT_ROOT / 'assets' / 'styles' / 'sunwise_theme.qss'

def build_sunwise_qss(dark: bool = False) -> str:
    palette = {
        'CANVAS': '#0F172A' if dark else '#F4F6F8',
        'SURFACE': '#1E293B' if dark else '#FFFFFF',
        'SIDEBAR': '#12251A' if dark else '#E8F5E9',
        'BORDER': '#334155' if dark else '#D7DEE5',
        'TEXT': '#F8FAFC' if dark else '#1E293B',
        'MUTED': '#CBD5E1' if dark else '#64748B',
        'ALTERNATE': '#172033' if dark else '#F8FAFC',
        'HEADER': '#14532D' if dark else '#1B5E20',
        'HEADER_TEXT': '#F8FAFC' if dark else '#FFFFFF',
        'TEXT_SELECTED': '#F8FAFC',
        'NAV_HOVER': '#244A31' if dark else '#D7EBD9',
        'GREEN': '#2E7D32' if dark else '#1B5E20',
        'BRAND_TEXT': '#4CAF50' if dark else '#1B5E20',
        'YELLOW': '#FBC02D',
        'CALENDAR_BG': '#1E293B' if dark else '#FFFFFF',
        'CALENDAR_HEADER': '#14532D' if dark else '#1B5E20',
        'CALENDAR_TEXT': '#F8FAFC' if dark else '#1E293B',
        'CALENDAR_MUTED': '#64748B' if dark else '#94A3B8',
        'CALENDAR_SELECTED_TEXT': '#0F172A',
        'CALENDAR_ALT': '#172033' if dark else '#F8FAFC',
        'CALENDAR_WEEKDAY_BG': '#1E3A2F' if dark else '#E8F5E9',
    }
    stylesheet = QSS_PATH.read_text(encoding='utf-8')
    for token, value in palette.items():
        stylesheet = stylesheet.replace('{{' + token + '}}', value)
    return stylesheet
