"""Run the real main.main() for the terminal tests, inside a throwaway fixture.

Every location outside HOME is redirected into MM_ROOT, send2trash is replaced
(the real one would fill the developer's Trash), and cleaning anything outside
MM_ROOT is refused.
"""
import os
import shutil
import sys

ROOT = os.path.realpath(os.environ["MM_ROOT"])
assert os.path.realpath(os.path.expanduser("~")) == os.path.join(ROOT, "home")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config

# before main is imported: some modules read the config at import time
config.CONFIG_PATH = os.path.join(ROOT, "config.json")

import cleaner
import main
import storage_watch
from modules import base, caches, login_items, logs, thermal, trash

caches.SYS_CACHE_DIR = os.path.join(ROOT, "syscaches")
logs.SYS_LOG_DIR = os.path.join(ROOT, "syslogs")
trash.VOLUMES_DIR = os.path.join(ROOT, "volumes")
base.added_time = lambda path, dir_fd=None: os.stat(
    path, dir_fd=dir_fd, follow_symlinks=False).st_mtime
base.LSOF = [*base.LSOF, "-a", "-p", str(os.getpid())]  # not every program on the machine
login_items._run_osascript = lambda: ""
thermal._has_passwordless_sudo = lambda: False
main.cleaner_mod.ERROR_LOG_PATH = main.Path(ROOT) / "error.log"
storage_watch.TMUTIL = os.path.join(ROOT, "bin", "tmutil")  # never thin the real snapshots
storage_watch.TRASH_EMPTY_HOUR = 0  # the e2e may run before 02:00; the unit tests pin the hour


def _fake_send2trash(path: str) -> str:
    if os.path.basename(path).startswith("locked"):
        raise OSError("Operation not permitted")
    binned = os.path.join(ROOT, "binned")
    os.makedirs(binned, exist_ok=True)
    return shutil.move(path, os.path.join(binned, os.path.basename(path)))


_real_clean_items = cleaner.clean_items


def _clean_inside_fixture_only(items, **kwargs):
    for item in items:
        assert os.path.realpath(item["path"]).startswith(ROOT + os.sep), item["path"]
    return _real_clean_items(items, **kwargs)


cleaner.send2trash = cleaner._move_to_trash = _fake_send2trash
cleaner.clean_items = _clean_inside_fixture_only
sys.argv = ["main.py", "--terminal", *sys.argv[1:]]
main.main()
