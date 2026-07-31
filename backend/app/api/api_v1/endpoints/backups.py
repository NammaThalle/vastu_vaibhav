"""Whether backups are being made and proven restorable."""
from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import settings
from app.schemas.backups import BackupStatusOut
from app.services.backups import read_status

router = APIRouter()


@router.get("/status", response_model=BackupStatusOut)
def backup_status() -> BackupStatusOut:
    status = read_status(settings.BACKUP_MOUNT)
    now = datetime.now(timezone.utc)
    return BackupStatusOut(
        enabled=status.enabled, last_backup_at=status.last_backup_at, snapshots=status.snapshots,
        restore_checked_at=status.restore_checked_at, restore_ok=status.restore_ok,
        restore_message=status.restore_message, problem=status.problem(now) if status.enabled else None)
