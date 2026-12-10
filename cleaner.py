import errno
import filecmp
import os
import shutil
import stat
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from send2trash import send2trash

from modules import dev_junk
from modules.base import binned_before, is_in_use, open_file_names, tree_state
from modules.downloads import is_protected

DEFAULT_TRASH_RETENTION_DAYS = 7
ERROR_LOG_PATH = Path.home() / "Library" / "Logs" / "mac-maid-error.log"


@dataclass
class CleanResult:
    moved: int = 0
    errors: int = 0
    bytes_freed: int = 0
    error_paths: list = field(default_factory=list)
    moved_paths: list = field(default_factory=list)
    skipped: int = 0
    changed_paths: list = field(default_factory=list)
    in_use_paths: list = field(default_factory=list)  # open, or open files unreadable
    kept_paths: list = field(default_factory=list)  # binned although permanent was asked


def log_errors(clean_result: CleanResult) -> None:
    """Append per-path failures so a rising error count can be diagnosed.

    error_paths was collected and discarded, which is why 602 nightly failures
    went unnoticed with an empty error log.
    """
    if not clean_result.error_paths:
        return
    stamp = date.today().isoformat()
    try:
        ERROR_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(ERROR_LOG_PATH, "a", encoding="utf-8", errors="backslashreplace") as f:
            for path, err in clean_result.error_paths:
                f.write(f"{stamp}\t{path}\t{err}\n")
    except OSError:
        pass  # logging must never break the run


def plan_items(items: list[dict]) -> tuple[list[dict], int]:
    """Drop candidates whose removal is already implied by an earlier one.

    Two sources of guaranteed failure, both seen in production:
      - the same path listed by two modules (browsers + caches both claim
        ~/Library/Caches/com.apple.Safari)
      - a path nested under an earlier candidate — trashing the parent takes
        the child with it, so the child then raises FileNotFoundError

    Pure: returns a new list, never mutates the input.
    """
    kept: list[dict] = []
    seen: set[str] = set()
    removed_roots: list[str] = []
    dropped = 0
    for item in items:
        path = os.path.normpath(item["path"])
        if path in seen:
            dropped += 1
            continue
        if any(path.startswith(root + os.sep) for root in removed_roots):
            dropped += 1
            continue
        seen.add(path)
        # An emptied trash folder still exists afterwards, so it does not
        # imply the removal of anything nested beneath it.
        # Nor does a folder that is only removed if it turns out to be empty.
        only_if_empty = (item.get("meta") or {}).get("only_if_empty")
        if item.get("action") != "empty-trash" and not only_if_empty:
            removed_roots.append(path)
        kept.append(item)
    return kept, dropped


def _entry_size(path: str) -> int:
    if os.path.isfile(path) or os.path.islink(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0
    total = 0
    for dirpath, _, filenames in os.walk(path):
        for f in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
            except OSError:
                pass
    return total


def _open_trash(trash_dir: str) -> int:
    """Open a Trash folder, refusing one reached through a link.

    A volume can carry a .Trashes, or a folder inside it, that points at any
    folder on the Mac. Deleting through the returned handle also means swapping
    the folder for a link afterwards redirects nothing.
    """
    path = os.path.normpath(trash_dir)  # a trailing slash would follow the link
    parent = os.path.dirname(path)
    checked = [path, parent] if os.path.basename(parent) == ".Trashes" else [path]
    if any(stat.S_ISLNK(os.lstat(p).st_mode) for p in checked):
        raise OSError("not emptied: it is a link, so what it points to is not the Trash")
    return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def empty_trash(trash_dir: str, older_than_days: int = DEFAULT_TRASH_RETENTION_DAYS,
                failures: list | None = None) -> tuple[int, int, int]:
    """Permanently remove entries binned more than `older_than_days` ago.

    Deletes the CONTENTS, never the trash folder itself — macOS recreates it,
    but removing it breaks Finder's Trash until reboot. Entries inside the
    retention window stay recoverable.

    Returns (removed, bytes_freed, errors). Each error is also added to
    `failures` as (path, message).
    """
    removed = freed = errors = 0
    failures = [] if failures is None else failures
    try:
        handle = _open_trash(trash_dir)
    except FileNotFoundError:
        return (0, 0, 0)
    except OSError as e:
        failures.append((trash_dir, str(e)))
        return (0, 0, 1)
    cutoff = time.time() - (older_than_days * 86400)
    try:
        try:
            names = os.listdir(trash_dir)
        except OSError as e:
            failures.append((trash_dir, str(e)))
            return (0, 0, 1)
        for name in names:
            path = os.path.join(trash_dir, name)
            try:
                if not binned_before(path, cutoff):
                    continue
                size = _entry_size(path)
                # Sizing takes time; the entry may have been written to or replaced
                if not binned_before(path, cutoff):
                    continue
                if stat.S_ISDIR(os.stat(name, dir_fd=handle, follow_symlinks=False).st_mode):
                    shutil.rmtree(name, dir_fd=handle)
                else:
                    os.remove(name, dir_fd=handle)
                removed += 1
                freed += size
            except OSError as e:
                errors += 1
                failures.append((path, str(e)))
    finally:
        os.close(handle)
    return (removed, freed, errors)


def _unchanged_since_scan(item: dict) -> bool:
    """Re-check a candidate that recorded what it looked like when scanned.

    Scanning and cleaning are not the same moment: seconds apart unattended,
    potentially hours apart behind the review UI. A directory written to in
    between is in use by something nobody has looked at, and for a dependency
    tree the deletion would raise no error anywhere. No recorded mtime means
    no claim was made, so nothing is re-checked.

    KNOWN LIMIT, pinned by a test: a directory's mtime moves when an entry is
    added or removed in it, not when something deeper down is rewritten. This
    catches an install or an uninstall, which is what happens to a node_modules
    between a scan and a clean; it does not catch an edit inside an existing
    package. It is a last line, not the guard — the guard is the dormancy rule
    in modules/dev_junk.py.
    """
    meta = item.get("meta") or {}
    # Mail and device backups cannot be rebuilt, so every file inside is checked.
    if "tree_state" in meta:
        try:
            return tree_state(item["path"]) == meta["tree_state"]
        except OSError:
            return False
    # Results saved by an earlier version noted only the newest mtime: not enough.
    if "tree_mtime" in meta:
        return False
    seen: float | None = meta.get("mtime")
    if seen is None:
        return True
    try:
        return abs(os.path.getmtime(item["path"]) - seen) < 1e-6
    except OSError:
        return False


def _repo_still_quiet(item: dict, budget: dict) -> bool:
    """A dependency tree is only taken while its project is STILL finished with.

    The scan answered that once per repository and cached it, then possibly
    waited hours behind the review UI; an edit in a sibling package since then
    would never be seen. So the whole question is asked again, uncached, now —
    and an unanswerable git is a refusal. No `recheck_parent` means the scan
    made no such claim.
    """
    parent = (item.get("meta") or {}).get("recheck_parent")
    return parent is None or dev_junk.still_project_junk(
        os.path.basename(item["path"]), parent, budget)


def _keeper_intact(item: dict) -> bool:
    """A duplicate may only go while a separate, identical copy of it remains.

    The keeper can be trashed, edited or replaced by a link between the scan and
    the click, which would make this the last copy.
    """
    keeper: str | None = (item.get("meta") or {}).get("duplicate_of")
    if keeper is None:
        return True
    try:
        return (not os.path.islink(keeper)
                and not os.path.samefile(keeper, item["path"])
                and filecmp.cmp(keeper, item["path"], shallow=False))
    except OSError:
        return False


def _still_allowed(item: dict) -> bool:
    """Nothing red-tagged since the scan may be taken."""
    root = (item.get("meta") or {}).get("red_tag_root")
    return root is None or not is_protected(item["path"], root)


def _remove_empty_folder(path: str) -> bool:
    """Remove a folder holding nothing but .DS_Store. False if it holds more.

    rmdir, never a recursive delete or a move: it refuses atomically, so a file
    arriving after the check below cannot be taken with the folder.
    """
    names = os.listdir(path)
    if any(name != ".DS_Store" for name in names):
        return False
    if names:
        os.remove(os.path.join(path, ".DS_Store"))
    try:
        os.rmdir(path)
    except OSError as e:
        if e.errno == errno.ENOTEMPTY:
            return False
        raise
    return True


def _move_to_trash(path: str) -> str:
    """send2trash's own Foundation call, keeping where the item landed."""
    from Foundation import NSURL, NSFileManager

    ok, url, error = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
        NSURL.fileURLWithPath_(path), None, None)
    if not ok:
        raise OSError(error.localizedFailureReason())
    return str(url.path())


def _bin_unchanged_tree(path: str, expected: str) -> bool:
    """Move a fingerprinted tree to the Trash, then check what actually went.

    Mail can be delivered between the last check and the move. After the move
    nothing more can arrive by this path, so a reading taken then covers the
    gap. A tree that differs, or cannot be read, is put back: False.

    Not deleted from the Trash by this clean, even under --permanent: a program
    holding a file open can still write to it after this reading. Emptying old
    Trash removes it later like anything else binned.
    """
    binned = _move_to_trash(path)
    try:
        unchanged = tree_state(binned) == expected
    except OSError:
        unchanged = False
    if not unchanged:
        try:
            # An empty folder made at `path` since is replaced, which loses nothing and
            # puts the mail back: macOS refuses to create anything in a replaced folder,
            # even through an open descriptor. One holding content makes this refuse.
            os.rename(binned, path)
        except OSError as e:
            raise OSError("changed while being moved and could not be put back; "
                          f"it is in the Trash at {binned}") from e
        return False
    return True


def clean_items(items: list[dict], permanent: bool = False,
                trash_retention_days: int = DEFAULT_TRASH_RETENTION_DAYS) -> CleanResult:
    result = CleanResult()
    planned, dropped = plan_items(items)
    result.skipped = dropped
    recheck_budget = dev_junk.new_recheck_budget()
    open_names: list[str] | None = None
    open_read = False
    for item in planned:
        path = item["path"]
        try:
            if item.get("action") == "empty-trash":
                removed, freed, errors = empty_trash(path, trash_retention_days,
                                                     result.error_paths)
                result.moved += removed
                result.bytes_freed += freed
                result.errors += errors
                if removed:
                    result.moved_paths.append(path)
                continue
            if (not _unchanged_since_scan(item) or not _still_allowed(item)
                    or not _repo_still_quiet(item, recheck_budget)):
                result.skipped += 1
                result.changed_paths.append(path)
                continue
            if (item.get("meta") or {}).get("skip_if_open"):
                if not open_read:
                    open_names, open_read = open_file_names(), True
                if is_in_use(path, open_names):
                    result.skipped += 1
                    result.in_use_paths.append(path)
                    continue
            if not os.path.exists(path):
                raise FileNotFoundError(f"Not found: {path}")
            if not _keeper_intact(item):
                raise OSError("kept: the copy it duplicates is gone or has changed")
            if (item.get("meta") or {}).get("only_if_empty"):
                if _remove_empty_folder(path):
                    result.moved += 1
                    result.moved_paths.append(path)
                else:
                    result.skipped += 1
                    result.changed_paths.append(path)
                continue
            expected = (item.get("meta") or {}).get("tree_state")
            if expected is not None:
                if not _bin_unchanged_tree(path, expected):
                    result.skipped += 1
                    result.changed_paths.append(path)
                    continue
                if permanent:
                    result.kept_paths.append(path)
            elif permanent:
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            else:
                send2trash(path)
            result.moved += 1
            if path not in result.kept_paths:  # asked to be gone, but still on disk
                result.bytes_freed += item.get("size_bytes", 0)
            result.moved_paths.append(path)
        except Exception as e:
            result.errors += 1
            result.error_paths.append((path, str(e)))
    return result
