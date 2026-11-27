"""Approval queue and installation schedule models."""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class Approval:
    id: int
    request_type: str
    reference_id: int
    status: str
    requested_by: int
    requester_name: str
    requested_at: str
    decision_remarks: str | None
    reference_number: str

@dataclass(frozen=True, slots=True)
class InstallationSchedule:
    id: int
    project_id: int
    project_code: str
    project_name: str
    customer_name: str
    scheduled_date: str
    start_time: str | None
    end_time: str | None
    installer: str | None
    status: str
    remarks: str | None
