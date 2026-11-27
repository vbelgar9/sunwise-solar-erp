"""RBAC-aware approval queue use cases."""
from models.approval import Approval
from models.user import User, UserRole
from repositories.approval_repo import ApprovalRepository
class ApprovalService:
    def __init__(self, repository=None): self.repository=repository or ApprovalRepository()
    def queue(self, status='PENDING'): return self.repository.list_queue(status)
    def approve(self, approval_id:int, user:User, remarks:str=''): return self._decide(approval_id,'APPROVED',user,remarks)
    def reject(self, approval_id:int, user:User, remarks:str): return self._decide(approval_id,'REJECTED',user,remarks)
    def return_for_revision(self, approval_id:int, user:User, remarks:str): return self._decide(approval_id,'RETURNED',user,remarks)
    def _decide(self, approval_id,status,user,remarks):
        if user.role != UserRole.SUPER_ADMIN: raise PermissionError('Only a Super Admin can decide approvals')
        if status in ('REJECTED','RETURNED') and not remarks.strip(): raise ValueError('Remarks are required')
        return self.repository.decide(approval_id,status,user.id,remarks)
