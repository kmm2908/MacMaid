import os
import time
from unittest.mock import patch
from modules.logs import scan

def test_scan_finds_old_logs(tmp_path):
    log_dir = tmp_path / "Logs"
    log_dir.mkdir()
    old_log = log_dir / "old.log"
    old_log.write_text("old log data")
    old_time = time.time() - (10 * 86400)
    os.utime(str(old_log), (old_time, old_time))

    with patch("modules.logs.USER_LOG_DIR", str(log_dir)), \
         patch("modules.logs.SYS_LOG_DIR", str(tmp_path / "syslog")), \
         patch("modules.logs.cfg.get", return_value=7):
        result = scan()

    assert result["category"] == "Logs"
    assert result["risk"] == "safe"
    assert any("old.log" in i["label"] for i in result["items"])

def test_scan_ignores_recent_logs(tmp_path):
    log_dir = tmp_path / "Logs"
    log_dir.mkdir()
    recent = log_dir / "recent.log"
    recent.write_text("recent")

    with patch("modules.logs.USER_LOG_DIR", str(log_dir)), \
         patch("modules.logs.SYS_LOG_DIR", str(tmp_path / "syslog")), \
         patch("modules.logs.cfg.get", return_value=7):
        result = scan()

    assert not any("recent.log" in i["label"] for i in result["items"])

def test_scan_missing_dirs(tmp_path):
    with patch("modules.logs.USER_LOG_DIR", str(tmp_path / "nope")), \
         patch("modules.logs.SYS_LOG_DIR", str(tmp_path / "nope2")), \
         patch("modules.logs.cfg.get", return_value=7):
        result = scan()
    assert result["items"] == []

def test_scan_respects_config_retention_days(tmp_path):
    log_dir = tmp_path / "Logs"
    log_dir.mkdir()
    old_log = log_dir / "old.log"
    old_log.write_text("old log data")
    # 5 days old — outside 7-day window but inside 3-day window
    old_time = time.time() - (5 * 86400)
    os.utime(str(old_log), (old_time, old_time))

    with patch("modules.logs.USER_LOG_DIR", str(log_dir)), \
         patch("modules.logs.SYS_LOG_DIR", str(tmp_path / "syslog")), \
         patch("modules.logs.cfg.get", return_value=3):
        result = scan()

    assert any("old.log" in i["label"] for i in result["items"])
    assert "3 days" in result["suggestion"]

BACKUP_LOGS = [
    "storage-backup-extdata.log", "storage-backup-mediassd.out", "storage-drive-copy.log",
    "storage-mount-share.log", "extdata-drive-backup.log", "extdata-nightly-mover.log",
    "photos-archive/weekly.log",
]


def _scan_aged(tmp_path, names, age_days, retention=7):
    log_dir = tmp_path / "Logs"
    for name in names:
        log = log_dir / name
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("x")
        then = time.time() - age_days * 86400
        os.utime(log, (then, then))

    with patch("modules.logs.USER_LOG_DIR", str(log_dir)), \
         patch("modules.logs.SYS_LOG_DIR", str(tmp_path / "syslog")), \
         patch("modules.logs.cfg.get", return_value=retention):
        result = scan()

    return {os.path.relpath(i["path"], log_dir) for i in result["items"]}


def test_scan_keeps_backup_job_logs_past_the_normal_retention(tmp_path):
    offered = _scan_aged(tmp_path, BACKUP_LOGS + ["other.log", "mac-maid-storage.log"], age_days=30)
    assert offered == {"other.log", "mac-maid-storage.log"}


def test_scan_offers_backup_job_logs_after_90_days(tmp_path):
    assert _scan_aged(tmp_path, BACKUP_LOGS, age_days=91) == set(BACKUP_LOGS)


def test_scan_never_shortens_a_longer_configured_retention_for_backup_logs(tmp_path):
    assert _scan_aged(tmp_path, BACKUP_LOGS, age_days=100, retention=120) == set()


def test_scan_gives_system_logs_no_backup_exception(tmp_path):
    system = tmp_path / "syslog"
    system.mkdir()
    log = system / "storage-drive-copy.log"
    log.write_text("x")
    then = time.time() - 30 * 86400
    os.utime(log, (then, then))

    with patch("modules.logs.USER_LOG_DIR", str(tmp_path / "nope")), \
         patch("modules.logs.SYS_LOG_DIR", str(system)), \
         patch("modules.logs.cfg.get", return_value=7):
        result = scan()

    assert [i["path"] for i in result["items"]] == [str(log)]
