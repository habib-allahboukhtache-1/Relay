from pydantic import BaseModel, ConfigDict


class RecoveryStatusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    retry_wait_jobs: int
    active_assignments: int
    expired_active_assignments: int
    overdue_active_assignments: int
    dead_letter_entries: int
    unhealthy_workers: int
    offline_workers: int
