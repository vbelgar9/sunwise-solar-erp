"""Use cases for project material reservation, quotation and OR issuance."""
from __future__ import annotations

from models.project_allocation import ProjectAllocation, AllocationItem, Project, QuotationReceipt
from models.user import User, UserRole
from repositories.project_allocation_repo import ProjectAllocationRepository
from reports.project_documents import render_project_document


class ProjectAllocationService:
    def __init__(self, repository: ProjectAllocationRepository | None = None) -> None:
        self.repository = repository or ProjectAllocationRepository()

    def projects(self) -> list[Project]: return self.repository.list_projects()
    def list_allocations(self) -> list[ProjectAllocation]: return self.repository.list_allocations()
    def items(self, allocation_id: int) -> list[AllocationItem]: return self.repository.list_items(allocation_id)

    def create(self, project_id: int, item_id: int, quantity: int, unit_price: float, user: User, notes: str = '') -> ProjectAllocation:
        self._positive(quantity, unit_price)
        return self.repository.create(project_id, [(item_id, quantity, unit_price)], user.id, notes.strip() or None)

    def submit(self, allocation_id: int, user: User) -> ProjectAllocation:
        return self.repository.set_status(allocation_id, 'PENDING_APPROVAL', user.id, 'SUBMIT')

    def approve(self, allocation_id: int, user: User) -> ProjectAllocation:
        self._admin(user)
        return self.repository.set_status(allocation_id, 'APPROVED', user.id, 'APPROVE')

    def reserve(self, allocation_id: int, user: User) -> ProjectAllocation:
        return self.repository.reserve(allocation_id, user.id)

    def generate_quotation(self, allocation_id: int, user: User) -> tuple[QuotationReceipt, str]:
        receipt = self.repository.create_document(allocation_id, 'QUOTATION', user.id)
        path = render_project_document(self.repository.get_allocation(allocation_id), self.items(allocation_id), receipt)
        return receipt, str(path)

    def generate_or(self, allocation_id: int, user: User) -> tuple[QuotationReceipt, str]:
        self._admin(user)
        receipt = self.repository.issue_or(allocation_id, user.id)
        path = render_project_document(self.repository.get_allocation(allocation_id), self.items(allocation_id), receipt)
        return receipt, str(path)

    @staticmethod
    def _admin(user: User) -> None:
        if user.role != UserRole.SUPER_ADMIN: raise PermissionError('Only a Super Admin can approve or generate an OR')

    @staticmethod
    def _positive(quantity: int, unit_price: float) -> None:
        if quantity <= 0: raise ValueError('Quantity must be greater than zero')
        if unit_price < 0: raise ValueError('Unit price cannot be negative')
