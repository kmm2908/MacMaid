import ctypes
import errno
import filecmp
import os
import shutil
import stat
import time
import uuid
from dataclasses import dataclass, field
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import NamedTuple
from send2trash import send2trash

from modules import dev_junk
from modules.base import added_time, binned_before, is_in_use, newest_mtime, open_file_names, private_size, tree_state
from modules.downloads import is_protected

DEFAULT_TRASH_RETENTION_DAYS = 7
_O_SEARCH = 0x40000000  # O_EXEC in <sys/fcntl.h>; Python does not name it
_RENAME_EXCL = 0x4  # <sys/stdio.h>: fail rather than replace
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


def _file_bytes(info: os.stat_result, allocated: bool) -> int:
    """st_size, or with `allocated` what is actually on disk: a sparse file frees far less than it claims.

    APFS clones still count in full here; whether blocks are shared cannot be read from stat.
    """
    return min(info.st_size, info.st_blocks * 512) if allocated else info.st_size


def _entry_size(name: str, dir_fd: int, allocated: bool = False, deadline: float | None = None) -> int:
    info = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    if not stat.S_ISDIR(info.st_mode):
        return _file_bytes(info, allocated)
    total = 0
    for _, _, filenames, folder in os.fwalk(name, dir_fd=dir_fd):
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError("sizing took too long")
        for f in filenames:
            if deadline is not None and time.monotonic() > deadline:
                raise TimeoutError("sizing took too long")
            try:
                total += _file_bytes(os.stat(f, dir_fd=folder, follow_symlinks=False), allocated)
            except OSError:
                pass
    return total


def _exclusive_bytes(name: str, dir_fd: int, deadline: float | None = None) -> int | None:
    """What deleting an entry frees: bytes no other file shares. None if any file cannot be read for it.

    A hard-linked file frees nothing until its last name goes, so it counts 0.
    """
    def own(f: str, folder: int) -> int | None:
        if os.stat(f, dir_fd=folder, follow_symlinks=False).st_nlink > 1:
            return 0
        return private_size(f, folder)

    if not stat.S_ISDIR(os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode):
        return own(name, dir_fd)
    total = 0
    for _, _, filenames, folder in os.fwalk(name, dir_fd=dir_fd):
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError("sizing took too long")
        for f in filenames:
            if deadline is not None and time.monotonic() > deadline:
                raise TimeoutError("sizing took too long")
            size = own(f, folder)
            if size is None:
                return None
            total += size
    return total


def _open_unlinked(path: str, access: int, dir_fd: int | None = None) -> int:
    try:
        return os.open(path, access | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dir_fd)
    except OSError as e:
        if stat.S_ISLNK(os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mode):
            raise OSError("not emptied: it is a link, so what it points to is not the Trash") from e
        raise


def _open_trash(trash_dir: str) -> int:
    """Open a Trash folder, refusing one reached through a link.

    A volume can carry a .Trashes, or a folder inside it, that points at any
    folder on the Mac. The open itself refuses the link, and a volume's Trash is
    opened from the handle on its .Trashes, so nothing can be swapped in between.
    """
    path = os.path.normpath(trash_dir)  # a trailing slash would follow the link
    parent, name = os.path.split(path)
    if os.path.basename(parent) != ".Trashes":
        return _open_unlinked(path, os.O_RDONLY)
    # .Trashes may be entered but not listed, so it cannot be opened for reading
    outer = _open_unlinked(parent, _O_SEARCH)
    try:
        return _open_unlinked(name, os.O_RDONLY, dir_fd=outer)
    finally:
        os.close(outer)


def _give_back(claim: str, name: str, dir_fd: int) -> None:
    """Restore a claimed entry's name, unless something newer has taken it."""
    if ctypes.CDLL(None).renameatx_np(
            dir_fd, os.fsencode(claim), dir_fd, os.fsencode(name), _RENAME_EXCL):
        raise OSError(f"not deleted, but left in the Trash as {claim}")


def _delete_checked(name: str, checked: os.stat_result, cutoff: float, dir_fd: int) -> bool:
    """Delete the entry that was age-checked, never one that took its name since.

    A rename moves whatever holds the name at that instant to a name nothing else
    uses, where it can be identified and then deleted. A folder is read through
    once more there, since a write deep inside does not change its own time.
    Anything else, or anything written since, gets its name back: False.
    """
    claim = f"macmaid-deleting-{uuid.uuid4().hex}"
    os.rename(name, claim, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    try:
        found = os.stat(claim, dir_fd=dir_fd, follow_symlinks=False)
        same = ((found.st_dev, found.st_ino, found.st_mtime_ns)
                == (checked.st_dev, checked.st_ino, checked.st_mtime_ns))
        is_folder = stat.S_ISDIR(found.st_mode)
        if same and is_folder:
            same = newest_mtime(claim, strict=True, dir_fd=dir_fd) < cutoff
        if same:
            if is_folder:
                shutil.rmtree(claim, dir_fd=dir_fd)
            else:
                os.remove(claim, dir_fd=dir_fd)
    except OSError:
        _give_back(claim, name, dir_fd)
        raise
    if not same:
        _give_back(claim, name, dir_fd)
    return same


def empty_trash(trash_dir: str, older_than_days: int = DEFAULT_TRASH_RETENTION_DAYS,
                failures: list | None = None,
                enough: Callable[[], bool] | None = None) -> tuple[int, int, int]:
    """Permanently remove entries binned more than `older_than_days` ago.

    Deletes the CONTENTS, never the trash folder itself — macOS recreates it,
    but removing it breaks Finder's Trash until reboot. Entries inside the
    retention window stay recoverable.

    Everything is listed, aged, sized and deleted through one handle on the
    folder, so what is checked is what gets deleted even if the path is swapped.

    With `enough`, entries go oldest-binned first and removal stops as soon as
    it returns True (it is asked before each one).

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
            names = os.listdir(handle)
        except OSError as e:
            failures.append((trash_dir, str(e)))
            return (0, 0, 1)
        if enough is not None:
            names.sort(key=lambda n: added_time(n, handle) or float("inf"))
        for name in names:
            if enough is not None and enough():
                break
            path = os.path.join(trash_dir, name)
            try:
                if not binned_before(name, cutoff, handle):
                    continue
                size = _entry_size(name, handle)
                # Sizing takes time; the entry may have been written to or replaced
                checked = os.stat(name, dir_fd=handle, follow_symlinks=False)
                if not binned_before(name, cutoff, handle):
                    continue
                if not _delete_checked(name, checked, cutoff, handle):
                    continue
                removed += 1
                freed += size
            except OSError as e:
                errors += 1
                failures.append((path, str(e)))
    finally:
        os.close(handle)
    return (removed, freed, errors)


class TrashEntry(NamedTuple):
    name: str
    size: int
    binned_at: float | None  # None: there is no trustworthy record, so nothing removes it by age
    exclusive: int | None = None  # bytes deleting it frees; None: not provable (clones share blocks)


def _binned_at(name: str, dir_fd: int, deadline: float | None = None) -> float | None:
    """The time `binned_before` measures an entry against: the latest of Date Added and any write inside."""
    info = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    is_folder = stat.S_ISDIR(info.st_mode)
    if not is_folder and info.st_nlink > 1:
        return None
    added = added_time(name, dir_fd)
    if added is None:
        return None
    latest = max(added, info.st_mtime)
    return max(latest, newest_mtime(name, strict=True, dir_fd=dir_fd, deadline=deadline)) if is_folder else latest


def trash_entries(trash_dir: str, min_bytes: int, failures: list | None = None,
                  deadline: float | None = None) -> tuple[list[TrashEntry], bool]:
    """Entries of a Trash folder holding at least `min_bytes` on disk, read through one handle, largest first.

    Read-only. The flag is False when `deadline` (a time.monotonic() value) or an unreadable
    folder stopped the listing before every entry was sized, or an entry changed while measured.
    """
    failures = [] if failures is None else failures
    try:
        handle = _open_trash(trash_dir)
    except FileNotFoundError:
        return [], True
    except OSError as e:
        failures.append((trash_dir, str(e)))
        return [], False
    found: list[TrashEntry] = []
    complete = True
    try:
        try:
            names = os.listdir(handle)
        except OSError as e:
            failures.append((trash_dir, str(e)))
            return [], False
        for name in names:
            if deadline is not None and time.monotonic() > deadline:
                complete = False
                break
            try:
                size = _entry_size(name, handle, allocated=True, deadline=deadline)
                if size >= min_bytes:
                    # Age is read either side: a write during or after the measure shows in the second
                    first = _binned_at(name, handle, deadline)
                    exclusive = _exclusive_bytes(name, handle, deadline)
                    # A new hard link or clone moves no mtime, so what it frees is measured again
                    if _exclusive_bytes(name, handle, deadline) != exclusive:
                        exclusive, complete = None, False
                    binned_at = _binned_at(name, handle, deadline)
                    complete = complete and binned_at == first
                    found.append(TrashEntry(name, size, binned_at, exclusive))
            except OSError as e:
                complete = False
                failures.append((os.path.join(trash_dir, name), str(e)))
    finally:
        os.close(handle)
    return sorted(found, key=lambda e: -e.size), complete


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
