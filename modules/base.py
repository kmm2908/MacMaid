import bisect
import ctypes
import hashlib
import os
import stat
import struct
import subprocess
import time
from typing import Literal

RiskLevel = Literal["safe", "review", "inform-only"]
ActionType = Literal["trash", "empty-trash", "none"]

# Alias for import compatibility
ModuleResult = dict

# macOS trash folder names: ~/.Trash on the boot volume, /Volumes/<x>/.Trashes elsewhere.
TRASH_DIR_NAMES = frozenset({".Trash", ".Trashes"})


def is_in_trash(path: str) -> bool:
    """True if path IS a trash folder or lives inside one.

    Scans must never descend into the trash: anything already there has been
    deleted once, and re-offering it inflates the freed-bytes count and makes
    the candidate list grow every night.
    """
    return any(part in TRASH_DIR_NAMES for part in os.path.normpath(path).split(os.sep))


class _AttrList(ctypes.Structure):
    _fields_ = [("bitmapcount", ctypes.c_ushort), ("reserved", ctypes.c_uint16),
                ("commonattr", ctypes.c_uint32), ("volattr", ctypes.c_uint32),
                ("dirattr", ctypes.c_uint32), ("fileattr", ctypes.c_uint32),
                ("forkattr", ctypes.c_uint32)]


# From <sys/attr.h>
_ATTR_BIT_MAP_COUNT = 5
_ATTR_CMN_RETURNED_ATTRS = 0x80000000
_ATTR_CMN_ADDEDTIME = 0x10000000
_FSOPT_NOFOLLOW = 0x1
_FSOPT_ATTR_CMN_EXTENDED = 0x20
_ATTR_CMNEXT_PRIVATESIZE = 0x8
_AT_FDCWD = -2  # From <fcntl.h>


def added_time(path: str, dir_fd: int | None = None) -> float | None:
    """When `path` was put into its current folder (Finder's "Date Added").

    With `dir_fd`, a relative `path` is looked up in that open folder.
    None if the file system cannot say.
    """
    wanted = _AttrList(_ATTR_BIT_MAP_COUNT, 0,
                       _ATTR_CMN_RETURNED_ATTRS | _ATTR_CMN_ADDEDTIME, 0, 0, 0, 0)
    # u32 length, 5 x u32 attributes returned, then the timespec
    buf = ctypes.create_string_buffer(40)
    try:
        failed = ctypes.CDLL(None).getattrlistat(
            ctypes.c_int(_AT_FDCWD if dir_fd is None else dir_fd),
            os.fsencode(path), ctypes.byref(wanted), buf,
            ctypes.c_size_t(len(buf)), ctypes.c_ulong(_FSOPT_NOFOLLOW))
    except (OSError, AttributeError):
        return None
    if failed or not struct.unpack_from("=I", buf.raw, 4)[0] & _ATTR_CMN_ADDEDTIME:
        return None
    seconds, nanoseconds = struct.unpack_from("=qq", buf.raw, 24)
    return seconds + nanoseconds / 1e9 if seconds > 0 else None


def private_size(path: str, dir_fd: int | None = None) -> int | None:
    """Bytes only this file holds: what deleting it frees. APFS clones and shared blocks count 0.

    None if the file system cannot say, so a caller must not assume anything is freed.
    """
    wanted = _AttrList(_ATTR_BIT_MAP_COUNT, 0, _ATTR_CMN_RETURNED_ATTRS, 0, 0, 0, _ATTR_CMNEXT_PRIVATESIZE)
    buf = ctypes.create_string_buffer(40)
    try:
        failed = ctypes.CDLL(None).getattrlistat(
            ctypes.c_int(_AT_FDCWD if dir_fd is None else dir_fd),
            os.fsencode(path), ctypes.byref(wanted), buf,
            ctypes.c_size_t(len(buf)), ctypes.c_ulong(_FSOPT_NOFOLLOW | _FSOPT_ATTR_CMN_EXTENDED))
    except (OSError, AttributeError):
        return None
    if failed or not struct.unpack_from("=5I", buf.raw, 4)[4] & _ATTR_CMNEXT_PRIVATESIZE:
        return None
    return struct.unpack_from("=q", buf.raw, 24)[0]


def binned_before(path: str, cutoff: float, dir_fd: int | None = None) -> bool:
    """True only if a Trash entry is known to have been binned before `cutoff`.

    Moving to Trash keeps the old modification time, so that alone would empty an
    old file the night it was binned. A later write anywhere inside still keeps
    the entry, and an unknown binned time always does. So does a hard-linked file:
    Apple documents Date Added as inconsistent for those.

    With `dir_fd`, `path` is a name in that open folder.
    Raises OSError if the entry cannot be fully read.
    """
    info = os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
    is_folder = stat.S_ISDIR(info.st_mode)
    if not is_folder and info.st_nlink > 1:
        return False
    added = added_time(path, dir_fd)
    if added is None or max(added, info.st_mtime) >= cutoff:
        return False
    return not is_folder or newest_mtime(path, strict=True, dir_fd=dir_fd) < cutoff


def binned_time_unknown(path: str) -> bool:
    """True if there is no trustworthy record of when this Trash entry was binned.

    Raises OSError if the entry cannot be read.
    """
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) and info.st_nlink > 1:
        return True
    return added_time(path) is None


def is_removable(path: str) -> bool:
    """True if this process could actually delete `path`.

    Removing an entry needs write+execute on its PARENT directory, not on the
    entry itself. Modules must not offer what the cleaner can never remove —
    root-owned paths like /private/var/log otherwise fail on every single run.
    """
    try:
        if os.stat(path).st_uid != os.getuid():
            return False
    except OSError:
        return False
    return os.access(os.path.dirname(path), os.W_OK | os.X_OK)


def _raise(error: OSError) -> None:
    raise error


def newest_mtime(path: str, strict: bool = False, dir_fd: int | None = None,
                 deadline: float | None = None) -> float:
    """Latest modification time of a folder or anything inside it.

    `strict` raises OSError rather than skip anything that cannot be read. Past `deadline`
    (a time.monotonic() value) it raises TimeoutError.
    """
    newest = os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mtime
    walk = os.fwalk(path, onerror=_raise if strict else None, dir_fd=dir_fd)
    for _, dirnames, filenames, folder in walk:
        for name in dirnames + filenames:
            if deadline is not None and time.monotonic() > deadline:
                raise TimeoutError("reading times took too long")
            try:
                newest = max(newest, os.stat(name, dir_fd=folder, follow_symlinks=False).st_mtime)
            except OSError:
                if strict:
                    raise
    return newest


def _tree_digest(path: str) -> str:
    digest = hashlib.sha256()

    def add(full: str) -> None:
        info = os.lstat(full)
        # Moving a folder changes its own change time (not that of anything inside),
        # and the cleaner compares this again after the move.
        changed_ns = 0 if full == path else info.st_ctime_ns
        digest.update(b"%s\0%d %d %d %d %d\0" % (
            os.fsencode(os.path.relpath(full, path)), info.st_mode, info.st_size,
            info.st_mtime_ns, changed_ns, info.st_ino))

    add(path)
    for dirpath, dirnames, filenames in os.walk(path, onerror=_raise):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            add(os.path.join(dirpath, name))
    return digest.hexdigest()


def tree_state(path: str) -> str:
    """Fingerprint of a folder and all inside it: names, kinds, sizes, times and inodes.

    The newest mtime alone misses any change made behind a future-dated file. The
    change time is included because a rewrite can put the old mtime back.
    Read twice: one walk misses what arrives in a folder it has already passed.
    Raises OSError if anything cannot be read, or the two readings differ, or the
    folder is a link: moving that would leave everything it points to where it is.
    """
    if os.path.islink(path):
        raise OSError(f"is a link, not the folder itself: {path}")
    first = _tree_digest(path)
    if _tree_digest(path) != first:
        raise OSError(f"changed while being read: {path}")
    return first


def make_item(path: str, size_bytes: int, label: str, meta: dict | None = None) -> dict:
    return {
        "path": path,
        "size_bytes": size_bytes,
        "label": label,
        "meta": meta or {},
    }


def make_result(
    category: str,
    risk: RiskLevel,
    action: ActionType = "trash",
    suggestion: str = "",
    items: list | None = None,
) -> dict:
    items = items or []
    # The browser refuses a delete by action alone, so the "trash" default must never reach it.
    if risk == "inform-only":
        action = "none"
    return {
        "category": category,
        "risk": risk,
        "items": items,
        "total_size_bytes": sum(i["size_bytes"] for i in items),
        "suggestion": suggestion,
        "action": action,
    }


# Tests narrow this to their own process: a machine-wide run blocks while any program
# has a file open on a stalled network share.
LSOF = ["/usr/sbin/lsof", "-n", "-w", "-F", "n"]
LSOF_TIMEOUT_SECONDS = 120
_abandoned_lsof: subprocess.Popen[bytes] | None = None


def open_file_names() -> list[str] | None:
    """Sorted names of every file this user's processes have open (working
    folders and running programs included), from one `lsof` run. None when it
    cannot be read: callers treat that as "something may be open".

    A process owned by another user is invisible without root, so a root-owned
    cache folder can still be in use unseen.
    """
    global _abandoned_lsof
    if _abandoned_lsof is not None:
        if _abandoned_lsof.poll() is None:  # still stuck: another would only join it
            return None
        _abandoned_lsof = None
    # Not subprocess.run or `with Popen`: both wait again after the kill, and an lsof
    # stuck on a network share cannot be killed.
    try:
        child = subprocess.Popen(LSOF, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    try:
        out, _ = child.communicate(timeout=LSOF_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        if child.returncode is None:
            child.kill()
            if child.stdout:
                child.stdout.close()
            try:
                child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                _abandoned_lsof = child
    if child.returncode != 0:  # a partial listing is not an answer
        return None
    raw = {line[1:] for line in out.decode("utf-8", "replace").splitlines()
           if line.startswith("n/")}
    # Never realpath these: they are other programs' files, and an lstat on a stalled
    # network share does not return. The kernel reports them resolved already, bar
    # socket paths under macOS's three fixed links.
    names = {os.path.normpath("/private" + n if n.split("/")[1] in ("tmp", "var", "etc") else n)
             for n in raw}
    return sorted(names) if names else None


def is_in_use(path: str, open_names: list[str] | None) -> bool:
    """True when `path`, or anything inside it, is open. Unknown counts as open."""
    if open_names is None:
        return True
    real = os.path.realpath(path)
    i = bisect.bisect_left(open_names, real)
    if i < len(open_names) and open_names[i] == real:
        return True
    j = bisect.bisect_left(open_names, real + "/")
    return j < len(open_names) and open_names[j].startswith(real + "/")
