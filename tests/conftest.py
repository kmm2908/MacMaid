import os

import pytest

import cleaner
import storage_watch
from modules import base
from modules.dev_junk import _GIT_ENV_STRIP


@pytest.fixture(autouse=True)
def _error_log_in_tmp(tmp_path_factory, monkeypatch):
    """A failed clean in a test must not be written to the real error log."""
    monkeypatch.setattr(cleaner, "ERROR_LOG_PATH", tmp_path_factory.mktemp("log") / "error.log")


@pytest.fixture(autouse=True)
def _lsof_sees_this_process_only(monkeypatch):
    """A machine-wide lsof hangs the suite while any program is stuck on a network share."""
    monkeypatch.setattr(base, "LSOF", [*base.LSOF, "-a", "-p", str(os.getpid())])


@pytest.fixture(autouse=True)
def tree_trash(tmp_path_factory, monkeypatch):
    """A fingerprinted tree goes to a throwaway Trash, never the developer's."""
    bin_dir = tmp_path_factory.mktemp("trash")

    def move(path: str) -> str:
        landed = str(bin_dir / os.path.basename(path))
        os.rename(path, landed)
        return landed

    monkeypatch.setattr(cleaner, "_move_to_trash", move)
    return bin_dir


@pytest.fixture(autouse=True)
def _no_real_snapshot_thinning(tmp_path_factory, monkeypatch):
    """A low-space check in a test must never delete the developer's Time Machine snapshots."""
    monkeypatch.setattr(storage_watch, "TMUTIL", str(tmp_path_factory.mktemp("no-tmutil") / "tmutil"))


@pytest.fixture
def binned_when_modified(monkeypatch):
    """Backdating mtime also backdates when the entry reached the Trash."""
    monkeypatch.setattr(
        base, "added_time",
        lambda path, dir_fd=None: os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mtime)


@pytest.fixture(autouse=True)
def isolate_git_env(request, monkeypatch):
    """Make the dev_junk tests independent of the invoking shell.

    Two groups, for two reasons:
      * `_GIT_ENV_STRIP` — variables that REDIRECT git or change what a
        pathspec means. Imported from production rather than copied, so the
        two cannot drift; production strips exactly these.
      * config and `GIT_CEILING_DIRECTORIES` — production deliberately honours
        both, so a value inherited from the developer's shell would decide the
        outcome of the positive tests. The tests that are *about* those inputs
        set them themselves, after this fixture has run.

    Scoped by module so a future test of git/environment behaviour elsewhere is
    not silently run under altered conditions.
    """
    if "dev_junk" not in request.module.__name__:
        return
    for var in (*_GIT_ENV_STRIP, "GIT_CEILING_DIRECTORIES"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
