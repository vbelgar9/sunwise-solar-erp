from datetime import date
from models.user import User, UserRole
from repositories.scheduling_repo import SchedulingRepository
class SchedulingService:
    def __init__(self,repository=None): self.repository=repository or SchedulingRepository()
    def projects(self): return self.repository.projects()
    def month(self,year,month): return self.repository.list(year,month)
    def save(self,project_id,scheduled_date,start,end,installer,status,remarks,user:User,schedule_id=None):
        if user.role != UserRole.SUPER_ADMIN: raise PermissionError('Only a Super Admin can manage installation schedules')
        if not scheduled_date: raise ValueError('Installation date is required')
        return self.repository.save(project_id,scheduled_date,start,end,installer,status,remarks.strip(),user.id,schedule_id)
