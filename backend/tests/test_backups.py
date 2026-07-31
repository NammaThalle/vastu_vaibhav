"""The weekly restore check, and the backup status the app shows."""
import gzip
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.cli.restore_check import check
from app.core.config import settings
from app.services.backups import STALE_AFTER_HOURS, read_status


def snapshot(folder: Path, name: str, age_hours: float = 1, clients: int = 3, damaged: bool = False) -> Path:
    """A small database shaped like the real one, gzipped, and dated age_hours ago."""
    raw = folder / "raw.db"
    with sqlite3.connect(raw) as db:
        for table in ("clients", "properties", "charges", "payments", "catalog_items"):
            db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO clients (id) VALUES (?)", [(i,) for i in range(clients)])
        db.execute("CREATE TABLE alembic_version (version_num TEXT)")
        db.execute("INSERT INTO alembic_version VALUES ('0011')")
    data = raw.read_bytes()
    raw.unlink()
    target = folder / name
    with gzip.open(target, "wb") as out:
        out.write(data[: len(data) // 2] if damaged else data)
    when = time.time() - age_hours * 3600
    os.utime(target, (when, when))
    return target


def test_a_good_snapshot_restores(tmp_path):
    snapshot(tmp_path, "vastu_2026-12-07_00-15-00.db.gz", clients=5)
    result = check(tmp_path)
    assert result["ok"] and result["counts"]["clients"] == 5 and result["alembic"] == "0011"
    assert "5 clients" in result["message"]


def test_a_damaged_or_empty_or_missing_snapshot_fails(tmp_path):
    assert check(tmp_path)["message"] == "no snapshot found"
    snapshot(tmp_path, "vastu_2026-12-07_00-15-00.db.gz", damaged=True)
    broken = check(tmp_path)
    assert not broken["ok"] and ("could not restore" in broken["message"] or "integrity" in broken["message"])
    snapshot(tmp_path, "vastu_2026-12-08_00-15-00.db.gz", clients=0)
    assert check(tmp_path)["message"] == "the restored copy has no clients"


def test_an_old_snapshot_fails_the_check(tmp_path):
    snapshot(tmp_path, "vastu_2026-12-01_00-15-00.db.gz", age_hours=24 * 5)
    assert "5 days old" in check(tmp_path)["message"]


def test_hand_named_snapshots_are_not_the_daily_one(tmp_path):
    snapshot(tmp_path, "vastu_2026-12-07_00-15-00.db.gz", age_hours=2)
    snapshot(tmp_path, "vastu_before-1.2.2_2026-12-07_11-31-54.db.gz", age_hours=0.1)
    status = read_status(tmp_path)
    assert status.snapshots == 1
    assert 1.9 < status.age_hours(datetime.now(timezone.utc)) < 2.1


def test_status_flags_what_needs_attention(tmp_path):
    now = datetime.now(timezone.utc)
    assert read_status(None).enabled is False and read_status(tmp_path / "nowhere").enabled is False
    assert read_status(tmp_path).problem(now) == "No backup has been made yet."

    snapshot(tmp_path, "vastu_2026-12-07_00-15-00.db.gz", age_hours=3)
    assert read_status(tmp_path).problem(now) is None

    (tmp_path / "restore-check.json").write_text(json.dumps({"checked_at": now.isoformat(), "ok": False, "message": "integrity check: bad"}))
    assert "restore check failed: integrity check: bad" in read_status(tmp_path).problem(now)

    (tmp_path / "restore-check.json").write_text(json.dumps(
        {"checked_at": (now - timedelta(days=12)).isoformat(), "ok": True, "message": "fine"}))
    assert "over ten days" in read_status(tmp_path).problem(now)

    snapshot(tmp_path, "vastu_2026-12-08_00-15-00.db.gz", age_hours=STALE_AFTER_HOURS + 5)
    os.remove(tmp_path / "vastu_2026-12-07_00-15-00.db.gz")
    assert "hours old" in read_status(tmp_path).problem(now)


async def test_the_api_reports_backup_status(api, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "BACKUP_MOUNT", str(tmp_path))
    snapshot(tmp_path, "vastu_2026-12-07_00-15-00.db.gz", age_hours=2)
    status = (await api.get("/api/v1/backups/status")).json()
    assert status["enabled"] and status["snapshots"] == 1 and status["problem"] is None
    assert (await api.get("/api/v1/home")).json()["backup_problem"] is None

    snapshot(tmp_path, "vastu_2026-12-09_00-15-00.db.gz", age_hours=60)
    os.remove(tmp_path / "vastu_2026-12-07_00-15-00.db.gz")
    assert "The last backup is 2 days old." == (await api.get("/api/v1/home")).json()["backup_problem"]

    monkeypatch.setattr(settings, "BACKUP_MOUNT", str(tmp_path / "missing"))
    assert (await api.get("/api/v1/backups/status")).json()["enabled"] is False
    assert (await api.get("/api/v1/home")).json()["backup_problem"] is None


def test_the_daily_backup_prunes_only_dated_snapshots(tmp_path, monkeypatch):
    from app.cli.backup import backup

    live = tmp_path / "live.db"
    with sqlite3.connect(live) as db:
        db.execute("CREATE TABLE clients (id INTEGER)")
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite+aiosqlite:///{live}")
    folder = tmp_path / "backups"
    folder.mkdir()
    for day in range(1, 5):
        snapshot(folder, f"vastu_2026-12-0{day}_00-15-00.db.gz", age_hours=100 - day)
    snapshot(folder, "vastu_before-1.2.2_2026-12-07_11-31-54.db.gz")

    made = backup(folder, keep=3)
    names = sorted(p.name for p in folder.glob("*.db.gz"))
    assert made.name in names and len([n for n in names if n[6:10].isdigit()]) == 3
    assert "vastu_before-1.2.2_2026-12-07_11-31-54.db.gz" in names and "vastu_2026-12-01_00-15-00.db.gz" not in names
