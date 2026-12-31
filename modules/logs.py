import os
import time
from modules.base import make_result, make_item, is_removable
import config as cfg

USER_LOG_DIR = os.path.expanduser("~/Library/Logs")
SYS_LOG_DIR = "/private/var/log"

# The backup jobs' logs, by the start of their name in USER_LOG_DIR. Several jobs run weekly,
# so the normal retention removed the history that shows whether they ran.
BACKUP_LOG_PREFIXES = ("storage-backup-", "storage-drive-copy", "storage-mount-share",
                       "extdata-drive-backup", "extdata-nightly-mover", "photos-archive")
BACKUP_LOG_RETENTION_DAYS = 90


def _find_old_logs(base: str, cutoff: float, backup_cutoff: float) -> list[dict]:
    items = []
    if not os.path.isdir(base):
        return items
    for dirpath, _, filenames in os.walk(base):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            try:
                stat = os.stat(fp)
                top = os.path.relpath(fp, base).split(os.sep)[0].lower()
                limit = backup_cutoff if top.startswith(BACKUP_LOG_PREFIXES) else cutoff
                if stat.st_mtime < limit and is_removable(fp):
                    items.append(make_item(fp, stat.st_size, f))
            except OSError:
                pass
    return items


def scan() -> dict:
    retention_days = cfg.get("log_retention_days") or 7
    now = time.time()
    cutoff = now - (retention_days * 86400)
    backup_cutoff = now - (max(retention_days, BACKUP_LOG_RETENTION_DAYS) * 86400)
    # The backup names mean nothing among the system logs, so those get the one cutoff.
    items = (_find_old_logs(USER_LOG_DIR, cutoff, backup_cutoff)
             + _find_old_logs(SYS_LOG_DIR, cutoff, cutoff))
    total = sum(i["size_bytes"] for i in items)
    size_mb = total / (1024 ** 2)
    return make_result(
        "Logs",
        "safe",
        action="trash",
        suggestion=f"Remove {len(items)} log files older than {retention_days} days ({size_mb:.0f} MB)",
        items=items,
    )
