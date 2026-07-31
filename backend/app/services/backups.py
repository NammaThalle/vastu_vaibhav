"""What the backup folder holds: the newest snapshot, and whether a restore of it was proven lately.

The daily job (app.cli.backup) writes vastu_YYYY-MM-DD_HH-MM-SS.db.gz into the folder and the weekly
restore check (app.cli.restore_check) writes restore-check.json beside them. Snapshots named by hand
before a release (vastu_before-...) are not counted as the daily one."""
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SNAPSHOT = re.compile(r"^vastu_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.db\.gz$")
RESULT_FILE = "restore-check.json"
STALE_AFTER_HOURS = 36
RESTORE_STALE_AFTER_DAYS = 10


@dataclass(frozen=True)
class BackupStatus:
    enabled: bool
    last_backup_at: datetime | None
    snapshots: int
    restore_checked_at: datetime | None
    restore_ok: bool | None
    restore_message: str | None

    def age_hours(self, now: datetime) -> float | None:
        return (now - self.last_backup_at).total_seconds() / 3600 if self.last_backup_at else None

    def problem(self, now: datetime) -> str | None:
        """What needs attention, in a sentence, or None when backups look healthy."""
        age = self.age_hours(now)
        if age is None:
            return "No backup has been made yet."
        if age > STALE_AFTER_HOURS:
            return f"The last backup is {int(age // 24)} days old." if age >= 48 else f"The last backup is {int(age)} hours old."
        if self.restore_ok is False:
            return f"The last restore check failed: {self.restore_message or 'see the log'}."
        if self.restore_checked_at and (now - self.restore_checked_at).days > RESTORE_STALE_AFTER_DAYS:
            return "The restore check has not run for over ten days."
        return None


def snapshots_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("vastu_*.db.gz") if SNAPSHOT.match(p.name))


def read_status(folder: str | Path | None) -> BackupStatus:
    path = Path(folder) if folder else None
    if path is None or not path.is_dir():
        return BackupStatus(False, None, 0, None, None, None)
    snapshots = snapshots_in(path)
    last = datetime.fromtimestamp(snapshots[-1].stat().st_mtime, timezone.utc) if snapshots else None
    checked_at = ok = message = None
    result = path / RESULT_FILE
    if result.is_file():
        try:
            data = json.loads(result.read_text())
            checked_at = datetime.fromisoformat(data["checked_at"])
            ok, message = bool(data["ok"]), data.get("message")
        except (ValueError, KeyError, OSError):
            ok, message = False, "The restore check result could not be read."
    return BackupStatus(True, last, len(snapshots), checked_at, ok, message)
