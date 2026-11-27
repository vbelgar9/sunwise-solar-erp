from repositories.audit_repo import AuditRepository
class AuditService:
    def __init__(self,repository=None): self.repository=repository or AuditRepository()
    def list(self,search=''): return self.repository.list(search)
