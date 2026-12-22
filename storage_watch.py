"""Hourly low-storage check: alert before macOS starts force-quitting apps to free space."""
import json
import math
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import cleaner
import config as cfg
import emailer
import fda_launcher
import history
from modules.trash import trash_dirs

GB = 1_000_000_000
STATE_PATH = Path.home() / "Library" / "Logs" / "mac-maid-storage-state.json"
TRASH_STATE_PATH = Path.home() / "Library" / "Logs" / "mac-maid-trash-emptied.json"
MAX_WARN_GB = 2000  # a hand-edited larger line would make every low-space run purge
LOW_SPACE_TRASH_DAYS = 2  # when space is under the warning line, Trash older than this goes
TRASH_EMPTY_HOUR = 2  # the hour the nightly clean used to empty it
DU_TIMEOUT_SECONDS = 120
TRASH_WORTH_EMPTYING = 5 * GB  # below this the alert does not ask for the Trash to be emptied
TMUTIL = "/usr/bin/tmutil"
THIN_TIMEOUT_SECONDS = 120
# tmutil takes 1-4. 4 can stop a backup in progress, so a warning asks gently.
THIN_URGENCY = {"warn": "1", "urgent": "4"}
TRASH_LIST_MIN = GB  # Trash entries smaller than this are not named in the email
TRASH_LIST_SECONDS = 60  # sizing a huge Trash must not hold the alert back
# Below this a folder is not worth naming as where the space went.
LOOK_THROUGH_MIN = GB
# Folders that hold an app's own state: deleting files inside by hand can lose data.
APP_STATE_FOLDERS = {"Chrome (~/Library/Application Support/Google/Chrome)",
                     "Claude Code sessions (~/.claude/projects)", "Codex (~/.codex)",
                     "videoscribe (~/.local/state/videoscribe)",
                     "Mail", "iPhone backups", "Xcode & simulators"}
# Folders macOS refuses outright without Full Disk Access
PROTECTED_FOLDERS = {"Trash", "Mail", "iPhone backups"}
SEVERITY = {"ok": 0, "warn": 1, "urgent": 2}

HOME = Path.home()
# A fixed shortlist, not the whole disk; the alert lists them largest first.
SPACE_USERS = [
    ("Trash", HOME / ".Trash"),
    ("Downloads", HOME / "Downloads"),
    ("Caches", HOME / "Library" / "Caches"),
    ("Xcode & simulators", HOME / "Library" / "Developer"),
    ("iPhone backups", HOME / "Library" / "Application Support" / "MobileSync" / "Backup"),
    ("Mail", HOME / "Library" / "Mail"),
    ("Desktop", HOME / "Desktop"),
    ("Documents", HOME / "Documents"),
    ("Chrome (~/Library/Application Support/Google/Chrome)", HOME / "Library" / "Application Support" / "Google" / "Chrome"),
    ("Claude Code sessions (~/.claude/projects)", HOME / ".claude" / "projects"),
    ("Codex (~/.codex)", HOME / ".codex"),
    ("uv cache (~/.cache/uv)", HOME / ".cache" / "uv"),
    ("videoscribe (~/.local/state/videoscribe)", HOME / ".local" / "state" / "videoscribe"),
]


def free_bytes() -> int:
    return shutil.disk_usage("/").free


def level(free: float, warn_gb: float, urgent_gb: float) -> str:
    if free < urgent_gb * GB:
        return "urgent"
    if free < warn_gb * GB:
        return "warn"
    return "ok"


def should_alert(current: str, state: dict, now: datetime, realert_hours: float) -> bool:
    if current == "ok":
        return False
    last = state.get("level", "ok")
    if SEVERITY[current] > SEVERITY.get(last, 0):
        return True
    try:
        alerted_at = datetime.fromisoformat(state["alerted_at"])
    except (KeyError, TypeError, ValueError):
        return True
    return now - alerted_at >= timedelta(hours=realert_hours)


class Measure(NamedTuple):
    bytes: int | None
    complete: bool = True
    blocked: bool = False
    timed_out: bool = False
    refused: bool = False  # the folder itself cannot be listed


def _refused(path: Path) -> bool:
    try:
        with os.scandir(path):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def _measure(path: Path) -> Measure:
    """du's total. When it could not read everything the total is only a minimum."""
    try:
        done = subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True,
                              timeout=DU_TIMEOUT_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        return Measure(None, complete=False, timed_out=True)
    except (OSError, ValueError):
        return Measure(None, complete=False)
    # macOS privacy protection (no Full Disk Access) reads differently from file permissions.
    blocked = "Operation not permitted" in done.stderr
    try:
        size = int(done.stdout.split()[0]) * 1024
    except (ValueError, IndexError):
        size = None
    return Measure(size, complete=done.returncode == 0 and size is not None, blocked=blocked,
                   refused=blocked and _refused(path))


def _size_text(measure: Measure) -> str:
    if measure.complete:
        return _gb(measure.bytes)
    # A minimum that would print as 0.0 GB says nothing about the folder.
    if measure.bytes is not None and measure.bytes >= GB / 10:
        return f"at least {_gb(measure.bytes)} (part of it could not be read)"
    if measure.timed_out:
        return "could not be measured (took too long)"
    if measure.blocked:
        return "could not be measured (macOS blocked access)"
    return "could not be measured"


def top_users() -> list[tuple[str, Measure]]:
    present = [(name, path) for name, path in SPACE_USERS if path.exists()]
    # All at once: one after another, each slow folder would add its own timeout to the wait for the alert.
    with ThreadPoolExecutor(max_workers=len(present) or 1) as pool:
        sized = list(zip([name for name, _ in present], pool.map(_measure, [path for _, path in present])))
    return sorted(sized, key=lambda u: -1 if u[1].bytes is None else u[1].bytes, reverse=True)


def local_snapshots() -> int | None:
    """How many local Time Machine snapshots the main disk holds; None if unknown."""
    try:
        done = subprocess.run(["tmutil", "listlocalsnapshots", "/"], capture_output=True, text=True,
                              timeout=30, check=False)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if done.returncode != 0:
        return None
    return sum(line.startswith("com.apple.TimeMachine.") for line in done.stdout.splitlines())


def _snapshot_lines(count: int | None) -> list[str]:
    if count is None:
        return ["", "Local Time Machine snapshots: could not be checked."]
    if not count:
        return []
    return ["", f"There are {count} local Time Machine snapshot(s) on this disk. Deleting files may not free "
                "their space until those snapshots are thinned."]


def notify(title: str, message: str) -> bool:
    """Show a banner. False if macOS did not take it."""
    # AppleScript cannot read \uXXXX escapes, so non-ASCII text has to go in as it is.
    text, heading = (json.dumps(value, ensure_ascii=False) for value in (message, title))
    script = f"display notification {text} with title {heading}"
    # A missing banner must not stop the email; it is logged so it is not lost silently.
    try:
        done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, errors="replace",
                              timeout=10, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"storage_watch: notification failed: {exc}")
        return False
    if done.returncode != 0:
        print(f"storage_watch: notification failed: {done.stderr.strip()}")
        return False
    return True


def _load_state() -> dict:
    try:
        state = json.loads(STATE_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return state if isinstance(state, dict) else {}


def _save_state(state: dict) -> None:
    try:
        STATE_PATH.write_text(json.dumps(state))
    except OSError as exc:
        print(f"storage_watch: could not save state to {STATE_PATH}: {exc}")


def usable_setting(key: str, value: object) -> float:
    """value when it is a positive number, otherwise the setting's default."""
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    return value if ok else cfg.DEFAULTS[key]


def _setting(key: str) -> float:
    return float(usable_setting(key, cfg.get(key)))


def _access_lines() -> list[str]:
    if fda_launcher.EXECUTABLE.exists():
        return [f"To let it measure them, give Full Disk Access (System Settings > Privacy & Security) to "
                f"\"MacMaid Storage Check\" in {fda_launcher.APP_DIR.parent}. That app can only run this check."]
    return ["Giving Full Disk Access (System Settings > Privacy & Security) to the Python below would let it "
            "measure them, but every other script run by that Python could then read your Mail, Trash "
            "and backups too:", f"  {sys.executable}"]


def probe() -> None:
    """Print what this run can measure: proof, from launchd, that the access works."""
    for name, measure in top_users():
        print(f"{name}: {_size_text(measure)}")
    unlisted: list[str] = []
    for trash_dir in trash_dirs(unlisted):
        try:
            print(f"{trash_dir}: {len(os.listdir(trash_dir))} entries")
        except OSError as exc:
            print(f"{trash_dir}: could not be opened ({exc.strerror})")
    for path in unlisted:
        print(f"{path}: could not be listed")


def _gb(n: float) -> str:
    return f"{n / GB:.1f} GB"


def _todo(users: list[tuple[str, Measure]]) -> str:
    """What the alert asks for: the largest folder measured, and the Trash only when it holds enough to matter."""
    # A partial reading under 0.1 GB prints as "could not be measured", so it cannot be named.
    measured = [(name, measure) for name, measure in users
                if measure.bytes and (measure.complete or measure.bytes >= GB / 10)]
    trash = next((measure for name, measure in measured if name == "Trash"), None)
    largest = max((u for u in measured if u[0] != "Trash" and u[1].bytes >= LOOK_THROUGH_MIN),
                  key=lambda u: u[1].bytes, default=None)
    trash_bytes = (trash.bytes or 0) if trash is not None else 0
    steps = []
    if trash is not None and trash_bytes >= TRASH_WORTH_EMPTYING:
        steps.append(f"empty the Trash ({_size_text(trash)}) if nothing in it is still needed (MacMaid only empties "
                     f"what has been there over {retention_days()} days)")
    if largest:
        if steps:
            which = "the largest other folder measured"
        elif trash_bytes > (largest[1].bytes or 0):
            which = "the largest folder measured apart from the Trash"
        else:
            which = "the largest folder measured"
        if largest[0] in APP_STATE_FOLDERS:
            steps.append(f"{largest[0]} ({_size_text(largest[1])}) is {which}; it holds an app's own data, so "
                         "clear it from inside that app rather than deleting files by hand")
        else:
            steps.append(f"look through {largest[0]} ({_size_text(largest[1])}), {which}")
    if not steps and not any(m.bytes is not None and (m.complete or m.bytes >= GB / 10) for _, m in users):
        return "Look for large files you no longer need: MacMaid could not measure any large folder this time"
    if not steps:
        return ("Look for large files you no longer need: no measured folder reached "
                "1 GB apart from the Trash, which is named only from 5 GB")
    text = ", then ".join(steps)
    # A folder name keeps its own spelling ("iPhone backups").
    return text[0].upper() + text[1:] if text.startswith(("empty", "look")) else text


def _when(moment: datetime, now: datetime) -> str:
    return moment.strftime("%H:%M") if moment.date() == now.date() else moment.strftime("%H:%M on %d %b")


def _trash_lines(now: datetime, current: str, warn_gb: float, snapshots: int | None,
                 cleaned: cleaner.CleanResult | None) -> tuple[list[str], bool]:
    """What the main disk's Trash holds in big entries and when the low-space rule takes each.

    The flag is True, for a warning only, when what goes within 24 hours brings free space (read
    again now) back over the warning line with no local snapshot holding it back, nothing already
    due is still there and the low-space cleanup had no failures, so the reader has nothing to do.
    """
    entries: list[cleaner.TrashEntry] = []
    complete = True
    failures: list = []
    unlisted: list[str] = []
    deadline = time.monotonic() + TRASH_LIST_SECONDS
    try:
        main_disk = os.stat(HOME).st_dev
    except OSError:
        return [], False
    for trash_dir in trash_dirs(unlisted):
        try:
            if os.stat(trash_dir).st_dev != main_disk:
                continue  # another volume's Trash frees nothing here
        except FileNotFoundError:
            continue
        except OSError:
            complete = False
            continue
        found, whole = cleaner.trash_entries(trash_dir, TRASH_LIST_MIN, failures, deadline)
        entries += found
        complete = complete and whole
    if unlisted or failures:
        complete = False
    if not entries:
        return [], False
    now_at = now.timestamp()
    lines = ["", f"Trash entries of {_gb(TRASH_LIST_MIN)} or more, and when the {LOW_SPACE_TRASH_DAYS}-day "
                 "low-space rule takes each:"]
    soon = 0
    overdue = False
    for entry in sorted(entries, key=lambda e: -e.size):
        if entry.binned_at is None:
            fate = "MacMaid cannot tell when it was binned, so it will not remove it"
        else:
            due_at = entry.binned_at + LOW_SPACE_TRASH_DAYS * 86400  # epoch seconds, as the cleaner counts: no DST drift
            due = datetime.fromtimestamp(due_at)
            if due_at <= now_at:
                fate = "old enough to go at the next check while space is low"
                overdue = True
            else:
                fate = f"goes at {_when(due, now)}"
                if due_at <= now_at + 86400:
                    soon += entry.exclusive or 0
        lines.append(f"  {entry.name}: {_gb(entry.size)}, {fate}")
    if not complete:
        lines.append("  (the list may be missing entries or be out of date: some could not be read, "
                     "changed while being measured, or sizing took too long)")
    clean = complete and not overdue and snapshots == 0 and not (cleaned and cleaned.errors)
    covered = current == "warn" and clean and soon > 0 and free_bytes() + soon >= warn_gb * GB
    if covered:
        lines.append(f"What goes within 24 hours ({_gb(soon)}) brings free space back over "
                     f"{_gb(warn_gb * GB)}, so nothing needs doing.")
    elif soon and snapshots:
        lines.append("Space freed by removing these may not show up while the local snapshots below exist.")
    return lines, covered


def _alert(current: str, free: int, cleaned: cleaner.CleanResult | None = None, thinned: bool = True,
           now: datetime | None = None) -> bool:
    to = cfg.get("email_report_to") or ""
    if not to:
        # A blank address means no email. The banner is then the whole alert.
        return notify("MacMaid — disk nearly full", f"{_gb(free)} free.")
    retention = retention_days()
    notify("MacMaid — disk nearly full", f"{_gb(free)} free. Details are in your email.")
    users = top_users()
    todo = _todo(users)
    snapshots = local_snapshots()
    warn_gb = _setting("storage_warn_gb")
    trash_lines, covered = _trash_lines(now or datetime.now(), current, warn_gb, snapshots, cleaned)
    subject = f"MacMaid: only {_gb(free)} free on the main disk"
    lines = [f"Free space on the main disk: {_gb(free)}.", "",
             "Sizes of selected common folders, largest first:"]
    lines += [f"  {name}: {_size_text(measure)}" for name, measure in users]
    lines += trash_lines
    lines += ["", f"MacMaid empties anything binned more than {retention} days ago once a day; "
                  "newer items stay until you empty the Trash yourself."]
    lines += [f"Below {_gb(_setting('storage_warn_gb') * GB)} free it first asks macOS to thin local Time Machine "
              f"snapshots, then empties Trash entries binned more than {LOW_SPACE_TRASH_DAYS} days ago, oldest first"
              + _low_space_outcome(cleaned)]
    if not thinned:
        lines += ["MacMaid could not thin the local Time Machine snapshots this time."]
    if any(name in PROTECTED_FOLDERS and measure.refused for name, measure in users):
        lines += ["", "macOS blocks this hourly check from some folders. You can leave it that way.", *_access_lines()]
    lines += _snapshot_lines(snapshots)
    lines += ["", "Below about 10 GB macOS starts force-quitting apps to reclaim space."]
    kind = {"urgent": todo} if current == "urgent" else {} if covered else {"action": todo}
    return emailer.send_report(subject, "\n".join(lines), to, **kind)


def _low_space_outcome(cleaned: cleaner.CleanResult | None) -> str:
    if cleaned is None or not (cleaned.moved or cleaned.errors):
        return ", and it found nothing to remove."
    text = f" (this run removed {cleaned.moved} item(s), {_gb(cleaned.bytes_freed)}"
    return text + (f"; {cleaned.errors} could not be removed, see the error log)." if cleaned.errors else ").")


def retention_days() -> int:
    """trash_retention_days when it is a whole number of at least 1, otherwise the default.

    A fraction would round down to 0 and make everything in the Trash old enough to delete.
    """
    value = cfg.get("trash_retention_days")
    ok = isinstance(value, int) and not isinstance(value, bool) and value >= 1
    return value if ok else cfg.DEFAULTS["trash_retention_days"]


def empty_old_trash(now: datetime) -> cleaner.CleanResult | None:
    """Once a day from 02:00, permanently remove Trash entries binned longer ago than the retention period.

    The nightly clean cannot open the Trash (no Full Disk Access); this check runs inside the app
    that has it. None when it is before 02:00 or it has already run today.
    """
    today = now.date().isoformat()
    if now.hour < TRASH_EMPTY_HOUR:
        return None
    try:
        done_on = json.loads(TRASH_STATE_PATH.read_text()).get("trash_emptied_on")
    except (OSError, json.JSONDecodeError, AttributeError):
        done_on = None
    if done_on == today:
        return None
    # Recorded first: a Trash that cannot be opened is reported once a day, not every hour.
    try:
        TRASH_STATE_PATH.write_text(json.dumps({"trash_emptied_on": today}))
    except OSError as exc:
        print(f"storage_watch: could not save state to {TRASH_STATE_PATH}: {exc}")
        return None  # without the record every hour would empty again
    retention = retention_days()
    result = cleaner.CleanResult()
    unlisted: list[str] = []
    for trash_dir in trash_dirs(unlisted):
        try:
            os.stat(trash_dir)
        except FileNotFoundError:
            continue  # nothing binned on that volume yet
        except OSError as exc:
            # empty_trash() would read this as "not a folder" and say nothing
            result.error_paths.append((trash_dir, str(exc)))
            continue
        removed, freed, _ = cleaner.empty_trash(trash_dir, retention, result.error_paths)
        result.moved += removed
        result.bytes_freed += freed
    result.error_paths += [(path, "could not be listed") for path in unlisted]
    result.errors = len(result.error_paths)
    cleaner.log_errors(result)
    history.record(result)
    return result


def _thin_snapshots_for_space(warn_gb: float) -> bool:
    """Ask macOS to delete local Time Machine snapshots, which hold the space of files already deleted.

    False if it was asked and did not do it cleanly. External backups are not touched.
    """
    if not math.isfinite(warn_gb) or warn_gb > MAX_WARN_GB:
        return True
    free = free_bytes()  # read now: snapshots cannot be brought back, so an older reading will not do
    current = level(free, warn_gb, _setting("storage_urgent_gb"))
    if free >= warn_gb * GB:  # not the level: an urgent line set above the warning line would ask for a negative amount
        return True
    urgent_gb = _setting("storage_urgent_gb")
    # An urgent line set above the warning line must not make a warning ask the way that can stop a backup.
    urgency = THIN_URGENCY["urgent" if current == "urgent" and urgent_gb <= warn_gb else "warn"]
    command = [TMUTIL, "thinlocalsnapshots", "/", str(math.ceil(warn_gb * GB - free)), urgency]
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace",
                              timeout=THIN_TIMEOUT_SECONDS, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"storage_watch: snapshot thinning failed: {exc}")
        return False
    if done.returncode != 0:
        print(f"storage_watch: snapshot thinning failed (exit {done.returncode}): {done.stderr.strip()}")
        return False
    return True


def _empty_trash_for_space(warn_gb: float) -> cleaner.CleanResult:
    """Under the warning line: remove Trash entries older than LOW_SPACE_TRASH_DAYS, oldest first, until free space is back above it."""
    result = cleaner.CleanResult()
    if not math.isfinite(warn_gb) or warn_gb > MAX_WARN_GB:
        return result
    unlisted: list[str] = []
    main_disk = os.stat(HOME).st_dev
    for trash_dir in trash_dirs(unlisted):
        try:
            # Another volume's Trash cannot free the main disk: only the seven-day rule applies there.
            if os.stat(trash_dir).st_dev != main_disk:
                continue
        except FileNotFoundError:
            continue
        except OSError as exc:
            result.error_paths.append((trash_dir, str(exc)))
            continue
        removed, freed, _ = cleaner.empty_trash(trash_dir, LOW_SPACE_TRASH_DAYS, result.error_paths,
                                                enough=lambda: free_bytes() >= warn_gb * GB)
        result.moved += removed
        result.bytes_freed += freed
    result.error_paths += [(path, "could not be listed") for path in unlisted]
    result.errors = len(result.error_paths)
    cleaner.log_errors(result)
    if result.moved or result.errors:
        history.record(result)
    return result


def check(now: datetime | None = None) -> str:
    now = now or datetime.now()
    empty_old_trash(now)
    free = free_bytes()
    warn_gb = _setting("storage_warn_gb")
    current = level(free, warn_gb, _setting("storage_urgent_gb"))
    cleaned = None
    thinned = True
    if current != "ok":
        thinned = _thin_snapshots_for_space(warn_gb)
        cleaned = _empty_trash_for_space(warn_gb)  # removes nothing if thinning was enough
        free = free_bytes()
        current = level(free, warn_gb, _setting("storage_urgent_gb"))
    state = _load_state()
    if current == "ok":
        _save_state({"level": "ok"})
        return current
    if should_alert(current, state, now, _setting("storage_realert_hours")) and _alert(current, free, cleaned, thinned, now):
        _save_state({"level": current, "alerted_at": now.isoformat()})
    return current
