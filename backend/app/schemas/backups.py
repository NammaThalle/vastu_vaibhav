from datetime import datetime

from pydantic import BaseModel, Field


class BackupStatusOut(BaseModel):
    enabled: bool = Field(description="The backup folder is visible to the app")
    last_backup_at: datetime | None
    snapshots: int
    restore_checked_at: datetime | None
    restore_ok: bool | None
    restore_message: str | None
    problem: str | None = Field(description="What needs attention, or null when backups look healthy")
