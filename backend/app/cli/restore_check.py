"""Prove the newest backup can be restored: unpack it into a scratch file, check the database is
sound, and compare what it holds with sensible limits. Writes restore-check.json beside the backups
(read by the app for its backup status) and exits with an error if anything is wrong.

Usage: python -m app.cli.restore_check --dest /backups [--max-age-days 3]
"""
import argparse
import gzip
import json
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app.services.backups import RESULT_FILE, snapshots_in
from app.utils.clock import utc_now

TABLES = ("clients", "properties", "charges", "payments", "catalog_items")


def check(dest: Path, max_age_days: int = 3, now: datetime | None = None) -> dict:
    """Returns the result, which is also what gets written: ok, message, the file checked, counts."""
    now = now or utc_now()
    result = {"checked_at": now.isoformat(), "ok": False, "message": "", "file": None, "counts": {}}
    snapshots = snapshots_in(dest)
    if not snapshots:
        result["message"] = "no snapshot found"
        return result
    newest = snapshots[-1]
    result["file"] = newest.name
    age = now - datetime.fromtimestamp(newest.stat().st_mtime, timezone.utc)
    if age.days > max_age_days:
        result["message"] = f"newest snapshot is {age.days} days old"
        return result
    try:
        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp) / "restored.db"
            with gzip.open(newest, "rb") as source, open(scratch, "wb") as target:
                shutil.copyfileobj(source, target)
            with sqlite3.connect(scratch) as db:
                verdict = db.execute("PRAGMA integrity_check").fetchone()[0]
                if verdict != "ok":
                    result["message"] = f"integrity check: {verdict}"
                    return result
                if db.execute("PRAGMA foreign_key_check").fetchall():
                    result["message"] = "foreign key problems in the restored copy"
                    return result
                for table in TABLES:
                    result["counts"][table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                result["alembic"] = db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    except (OSError, EOFError, sqlite3.Error) as error:
        result["message"] = f"could not restore: {error}"
        return result
    if result["counts"]["clients"] == 0:
        result["message"] = "the restored copy has no clients"
        return result
    result["ok"] = True
    result["message"] = f"restored {newest.name}: " + ", ".join(f"{n} {t}" for t, n in result["counts"].items())
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--max-age-days", type=int, default=3)
    args = parser.parse_args()
    result = check(args.dest, args.max_age_days)
    (args.dest / RESULT_FILE).write_text(json.dumps(result, indent=2))
    print(("OK: " if result["ok"] else "FAILED: ") + result["message"])
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
