import math
import os
import re
import stat
import subprocess
import time
from modules.base import (make_result, make_item, TRASH_DIR_NAMES, is_in_trash, is_removable,
                          open_file_names, is_in_use)
import config as cfg

XCODE_DERIVED = os.path.expanduser("~/Library/Developer/Xcode/DerivedData")
PIP_CACHE = os.path.expanduser("~/Library/Caches/pip")
NPM_CACHE = os.path.expanduser("~/.npm/_cacache")

TARGET_DIRS = {"node_modules", "__pycache__", ".mypy_cache", ".pytest_cache"}
TARGET_EXTS = {".pyc"}


def _dir_size(path: str) -> int:
    total = 0
    for dirpath, _, filenames in os.walk(path):
        for f in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
            except OSError:
                pass
    return total


# Second condition, deliberately belt-and-braces: some installed software IS a
# git checkout (a tool installed by `git clone` + `npm install`), which the
# tracked-neighbour test alone cannot tell from a project. These are the places
# software installs itself to. Matched as path segments, case-insensitively,
# against the RESOLVED path so a relative root or a symlink cannot slip past.
INSTALLED_SOFTWARE_MARKERS = (
    "/.vscode/", "/.vscode-server/", "/.vscode-insiders/",
    "/.vscode-server-insiders/", "/.cursor/", "/.codex/", "/.claude/plugins/",
    "/.npm/", "/.nvm/", "/.bun/", "/.deno/", "/.cache/", "/.cargo/", "/.gem/",
    "/.pyenv/", "/.rbenv/", "/.nodenv/", "/.oh-my-zsh/", "/.krew/",
    "/.local/share/", "/.local/lib/", "/.local/bin/",
    "/library/application support/", "/library/python/", "/library/caches/",
    "/.venv/", "/venv/", "/site-packages/",
)

# Whole subtrees of $HOME that hold installed things, never developed ones.
HOME_INSTALL_ROOTS = (
    ".config", ".local", ".asdf", ".sdkman", ".docker", ".terraform.d",
    "Applications", "Library", "bin", "opt", "sdk", "go",
)

# A macOS bundle is installed software wherever it lives — including on the
# external volume, which HOME_INSTALL_ROOTS cannot reach.
BUNDLE_SUFFIXES = (".app", ".framework", ".bundle", ".plugin", ".xpc")

# Variables that REDIRECT git to another repository or index. `git -C` does not
# override them, so an inherited one would let an unrelated repository's index
# answer for a directory that is in no repository at all.
# GIT_CEILING_DIRECTORIES is deliberately NOT here: it *restricts* discovery, so
# stripping it would widen the search past a boundary the user set on purpose.
_GIT_ENV_STRIP = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_DISCOVERY_ACROSS_FILESYSTEM", "GIT_NAMESPACE", "GIT_PREFIX",
    # These change what `:(glob)*` MEANS. GIT_LITERAL_PATHSPECS=1 makes it a
    # literal filename, which matches nothing and exits 0 — every candidate
    # declined, and the scan reporting itself complete.
    "GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS",
    "GIT_ICASE_PATHSPECS",
)

GIT_TIMEOUT_SECONDS = 10
# A scan-wide ceiling on time spent IN GIT, not wall clock: a malfunctioning git
# would otherwise cost `candidate directories × GIT_TIMEOUT_SECONDS`, while a
# wall-clock deadline would instead be eaten by a slow filesystem walk and
# decline candidates git never got to look at. Past it, everything is declined —
# under-cleaning is the safe direction.
# Measured 2026-09-01 on the real configured roots (~/ and /Volumes/Ext Data):
# 313 candidate directories, 1.7s of git time, 69s of wall clock. 60s is ~35x
# the observed need, so it bounds a malfunction without touching a normal run.
GIT_SCAN_BUDGET_SECONDS = 60
# Neither is ever a resolved path, so neither can collide with a cache key.
_SPENT_KEY = ""
_DEGRADED_KEY = "?"
_WALK_SPENT_KEY = "!"

# A scan-wide ceiling on time spent reading UNTRACKED trees for recent writes
# (`_written_since`). git collapses an untracked folder to one line, so an old
# build tree of a million files would otherwise be walked end to end, nightly,
# with nothing to stop it. Past the ceiling the repository is read as active —
# spared — and counted into the suggestion like any other unanswered question.
WALK_SCAN_BUDGET_SECONDS = 60

# Tracked evidence that bytecode and tool caches here are regenerable from
# source in this very directory. A frozen application ships .pyc with the .py
# stripped — deleting one of those is permanent, and a tracked README is not
# evidence of anything.
PY_PROJECT_FILES = frozenset({
    "pyproject.toml", "setup.py", "setup.cfg", "tox.ini", "pytest.ini",
    "mypy.ini", "requirements.txt", "Pipfile", "conftest.py",
})


def _new_cache() -> dict:
    return {_SPENT_KEY: 0.0, _DEGRADED_KEY: 0, _WALK_SPENT_KEY: 0.0}


def _is_installed_software_path(path: str) -> bool:
    """Match against the RESOLVED path: a relative scan root such as `.vscode`,
    or a symlink pointing into one, would otherwise sidestep every marker."""
    real = os.path.realpath(path).lower()
    if any(marker in real + os.sep for marker in INSTALLED_SOFTWARE_MARKERS):
        return True
    if any(
        seg.endswith(BUNDLE_SUFFIXES)
        for seg in real.split(os.sep)
    ):
        return True
    home = os.path.realpath(os.path.expanduser("~")).lower()
    return any(
        (real + os.sep).startswith(os.path.join(home, d.lower()) + os.sep)
        for d in HOME_INSTALL_ROOTS
    )


def _tracked_names(parent: str, cache: dict) -> frozenset:
    """The names git tracks *directly* in `parent` — not recursively.

    Asking git itself is what makes the rule hold: an ancestor `.git` is not
    enough, because installed software routinely lives untracked and ignored
    inside a checkout (`~/.claude/plugins/cache/…`, `.venv/…/site-packages/…`),
    and a `.git` at a broad scan root would otherwise bless everything beneath
    it. `:(glob)*` is a pathspec whose `*` does not cross a directory boundary,
    so the listing stays bounded to `parent` however large the repository is.

    Anything git cannot answer for — no repository, no git binary, a malformed
    or dangling marker, a hang — comes back empty, which is a decline.
    """
    key = os.path.realpath(parent)
    if key in cache:
        return cache[key]
    names: frozenset = frozenset()
    remaining = GIT_SCAN_BUDGET_SECONDS - cache.get(_SPENT_KEY, 0.0)
    if remaining <= 0:
        cache[_DEGRADED_KEY] = cache.get(_DEGRADED_KEY, 0) + 1
        cache[key] = names
        return names
    env = {k: v for k, v in os.environ.items() if k not in _GIT_ENV_STRIP}
    # git's diagnostics are translated; the non-repository answer is matched on
    # its text below, so pin the locale rather than the reader's language.
    env.update(LC_ALL="C", LANG="C", LANGUAGE="")
    started = time.monotonic()
    try:
        r = subprocess.run(
            ["git", "-C", key, "ls-files", "-z", "--", ":(glob)*"],
            capture_output=True, env=env, check=False,
            # the remaining budget, so the ceiling is a ceiling
            timeout=min(GIT_TIMEOUT_SECONDS, remaining),
        )
        if r.returncode == 0:
            names = frozenset(
                n.decode("utf-8", "replace")
                for n in r.stdout.split(b"\0") if n
            )
        elif b"not a git repository" not in r.stderr:
            # THAT is an ordinary answer for most of the filesystem. Anything
            # else — dubious ownership, a corrupt index, a permission problem —
            # means the question went unanswered, which is not the same as "no".
            cache[_DEGRADED_KEY] = cache.get(_DEGRADED_KEY, 0) + 1
    except (OSError, ValueError, subprocess.SubprocessError):
        cache[_DEGRADED_KEY] = cache.get(_DEGRADED_KEY, 0) + 1
    finally:
        cache[_SPENT_KEY] = cache.get(_SPENT_KEY, 0.0) + (time.monotonic() - started)
    # An index entry is not a file: a tracked path deleted from the working tree,
    # replaced by a directory, or left out by a sparse checkout, still appears
    # in `ls-files`.
    cache[key] = frozenset(n for n in names if os.path.isfile(os.path.join(key, n)))
    return cache[key]


# A tracked manifest proves node_modules can be REINSTALLED, not that it should
# be deleted. Liveness is the missing half, and the age of the newest commit is
# the signal that holds: measured 2026-09-08, every node_modules the sweep
# offered belonged to a repository committed to that same day, while tracked
# files sitting in those same directories were up to 152 days old. Source mtime
# says which corner of a project is busy; the repository says whether anyone is
# still there at all.
DORMANT_DAYS_DEFAULT = 180
# Neither is ever a resolved path, so neither can collide with a cache key.
_ROOT_PREFIX = "root:"
_AGE_PREFIX = "age:"
_ACTIVE_PREFIX = "active:"


def _dormant_days() -> float:
    """Read at call time — a module-level constant would freeze the config.

    Anything that would switch the protection off (0, a negative, a bool, a
    non-number, an infinity) is refused in favour of the default: a window of
    zero makes every project dormant, which is the incident this rule exists
    to stop, and a malformed value would otherwise raise and take the whole
    module down mid-scan.
    """
    v = cfg.get("dev_junk_dormant_days")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return float(DORMANT_DAYS_DEFAULT)
    if not math.isfinite(v) or v < 1:
        return float(DORMANT_DAYS_DEFAULT)
    return float(v)


def _git_answer(parent: str, args: list[str], cache: dict,
                ordinary: bytes = b"", partial: bytes = b"") -> bytes | None:
    """One read-only git question, charged to the scan-wide budget.

    None means git did not answer, which every caller treats as a decline.
    `ordinary` names a stderr fragment that is a legitimate answer rather than
    a malfunction, so it is not counted into the incomplete-scan tally.
    `partial` names a warning git prints while still exiting 0, meaning the
    answer is incomplete.
    """
    remaining = GIT_SCAN_BUDGET_SECONDS - cache.get(_SPENT_KEY, 0.0)
    if remaining <= 0:
        cache[_DEGRADED_KEY] = cache.get(_DEGRADED_KEY, 0) + 1
        return None
    env = {k: v for k, v in os.environ.items() if k not in _GIT_ENV_STRIP}
    env.update(LC_ALL="C", LANG="C", LANGUAGE="")
    started = time.monotonic()
    try:
        r = subprocess.run(
            ["git", "-C", parent, *args],
            capture_output=True, env=env, check=False,
            timeout=min(GIT_TIMEOUT_SECONDS, remaining),
        )
        if r.returncode == 0 and not (partial and partial in r.stderr):
            return r.stdout
        if not ordinary or ordinary not in r.stderr:
            cache[_DEGRADED_KEY] = cache.get(_DEGRADED_KEY, 0) + 1
    except (OSError, ValueError, subprocess.SubprocessError):
        cache[_DEGRADED_KEY] = cache.get(_DEGRADED_KEY, 0) + 1
    finally:
        cache[_SPENT_KEY] = cache.get(_SPENT_KEY, 0.0) + (time.monotonic() - started)
    return None


def _repo_root(parent: str, cache: dict) -> str | None:
    """Top of the working tree holding `parent`, or None if git cannot say."""
    key = _ROOT_PREFIX + os.path.realpath(parent)
    if key in cache:
        cached: str | None = cache[key]
        return cached
    out = _git_answer(parent, ["rev-parse", "--show-toplevel"], cache)
    # Only git's own newline: a directory name may end in a space.
    root = os.fsdecode(out).removesuffix("\n") if out else ""
    cache[key] = root or None
    return root or None


def _head_age_days(parent: str, cache: dict) -> float | None:
    """Days since the newest commit anywhere in the repository holding `parent`.

    `--all` rather than HEAD: a checkout parked on a stale branch is not an
    abandoned repository, and reading HEAD alone would call it one.

    None whenever git cannot answer — an unborn HEAD, a hang, a missing binary,
    an exhausted budget — which is a decline, the same fail-closed direction as
    the rest of this module. Only ever called once a tracked manifest has been
    found, so the repository is already known to exist and the call is cheap.
    Cached by repository: every package in a monorepo shares one answer.
    """
    root = _repo_root(parent, cache)
    if root is None:
        return None
    key = _AGE_PREFIX + root
    if key in cache:
        cached: float | None = cache[key]
        return cached
    age: float | None = None
    out = _git_answer(
        root, ["log", "--all", "-1", "--format=%ct"], cache,
        ordinary=b"does not have any commits",
    )
    if out is not None and out.strip():
        try:
            age = (time.time() - int(out.strip())) / 86400.0
        except ValueError:
            age = None
    cache[key] = age
    return age


class _WalkDeadline(Exception):
    """The untracked-tree walk ran out of its time budget."""


def _written_since(path: str, cutoff: float, deadline: float) -> bool:
    """Whether an untracked entry, or anything under it, is newer than `cutoff`.

    git collapses an untracked directory to one line, and rewriting a file deep
    inside moves no directory mtime, so the files themselves have to be read.
    Artefact directories are read but not entered: tool caches are written
    inside them by merely running a project. Iterative, so depth cannot exhaust
    the stack. Raises OSError for anything unreadable and _WalkDeadline once
    `time.monotonic()` passes `deadline`.
    """
    st = os.lstat(path)
    if st.st_mtime > cutoff:
        return True
    if not stat.S_ISDIR(st.st_mode) or os.path.basename(path) in TARGET_DIRS:
        return False
    pending = [path]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for e in entries:
                if time.monotonic() >= deadline:
                    raise _WalkDeadline
                est = e.stat(follow_symlinks=False)
                if est.st_mtime > cutoff:
                    return True
                if stat.S_ISDIR(est.st_mode) and e.name not in TARGET_DIRS:
                    pending.append(e.path)
    return False


def _repo_has_activity(parent: str, window: float, cache: dict) -> bool | None:
    """Whether the repository holding `parent` has work in flight.

    A tracked change counts however old it is. An untracked path counts only if
    written inside the window — a leftover file, or a node_modules nobody
    gitignored, would otherwise block the repository for ever.
    None means git could not answer, which callers treat as activity.
    """
    root = _repo_root(parent, cache)
    if root is None:
        return None
    key = _ACTIVE_PREFIX + root
    if key in cache:
        cached: bool | None = cache[key]
        return cached
    out = _git_answer(
        root,
        ["--no-optional-locks", "status", "--porcelain", "-z", "-unormal"],
        cache, partial=b"could not open directory",
    )
    active: bool | None = None
    if out is not None:
        cutoff = time.time() - window * 86400
        started = time.monotonic()
        deadline = started + max(
            0.0, WALK_SCAN_BUDGET_SECONDS - cache.get(_WALK_SPENT_KEY, 0.0))
        try:
            active = any(
                not entry.startswith(b"?? ")
                or _written_since(
                    os.path.join(root, os.fsdecode(entry[3:]).rstrip("/")),
                    cutoff, deadline)
                for entry in out.split(b"\0") if entry
            )
        except _WalkDeadline:
            cache[_DEGRADED_KEY] = cache.get(_DEGRADED_KEY, 0) + 1
            active = None
        except OSError:
            active = None
        finally:
            cache[_WALK_SPENT_KEY] = (
                cache.get(_WALK_SPENT_KEY, 0.0) + (time.monotonic() - started))
    cache[key] = active
    return active


def _worked_on_recently(parent: str, window: float, cache: dict) -> bool:
    """Local activity that a commit date cannot see.

    A commit date says when the project last moved forward; it says nothing
    about a fresh clone of an old repository that was installed this morning,
    or a checkout being edited without commits. So: every immediate entry of
    the project directory — the artefact itself, the manifest, and anything
    gitignored beside them, which `git status` does not report — plus the
    directory's own mtime, plus work in flight anywhere in the repository.

    `.git` is excluded deliberately: its mtime moves when git takes a lock, so
    this module's own queries would otherwise make every repository look busy.

    The documented limit: a GITIGNORED file buried in a subdirectory is not
    seen. Fail closed: an unreadable mtime or an unanswerable git counts as
    activity.
    """
    cutoff = time.time() - window * 86400
    try:
        paths = [parent] + [e.path for e in os.scandir(parent)
                            if os.path.basename(e.path) != ".git"]
    except OSError:
        return True
    for path in paths:
        try:
            if os.path.getmtime(path) > cutoff:
                return True
        except OSError:
            return True
    return _repo_has_activity(parent, window, cache) is not False


# Only a RECOGNISED interpreter tag is stripped. Splitting on the first dot
# would map `pkg.mod.cpython-312.pyc` to `pkg.py`, letting a tracked `pkg.py`
# authorise deletion of bytecode belonging to a `pkg.mod.py` that no longer
# exists — the exact source-stripped case this rule is for.
# PyPy writes `pypy39`: no hyphen, and nothing may follow the digits but the
# suffixes below. pytest appends its version verbatim, pre-releases included:
# `cpython-312-pytest-9.1.0.dev0`.
_PYTEST_SUFFIX = (
    r"-pytest-\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?"
    r"(?:\+[0-9a-z]+(?:\.[0-9a-z]+)*)?"
)
_CACHE_TAG = re.compile(
    r"\.(?:(?:cpython|pypy|jython|ironpython|graalpy)-[^.]+?|pypy\d+)"
    rf"(?:{_PYTEST_SUFFIX})?(?:\.opt-\d+)?$",
    re.IGNORECASE,
)


def _source_of(pyc_name: str) -> str:
    """`mod.cpython-312.pyc`, `pkg.mod.cpython-312.opt-1.pyc`, `mod.pyc`."""
    return _CACHE_TAG.sub("", pyc_name[: -len(".pyc")]) + ".py"


def _bytecode_is_regenerable(name: str, parent: str, tracked: frozenset) -> bool:
    """Every .pyc must map to tracked source that is still on disk.

    A frozen application ships bytecode with the source stripped; deleting one
    of those is permanent. An unrelated tracked `mod.py` in the same directory
    says nothing about `stale.pyc` sitting beside it.
    """
    if name.endswith(".pyc"):
        return _source_of(name) in tracked
    try:
        entries = os.listdir(os.path.join(parent, name))
    except OSError:
        return False
    pycs = [e for e in entries if e.endswith(".pyc")]
    return bool(pycs) and all(_source_of(e) in tracked for e in pycs)


def _is_project_junk(name: str, parent: str, cache: dict) -> bool:
    """Fail closed: offer an artefact only when it is provably project junk.

    Deleting a dependency produces no error anywhere — the cleaner reports
    success and so does the broken caller — so an undecidable path is declined.
    """
    if _is_installed_software_path(parent):
        return False
    tracked = _tracked_names(parent, cache)
    if name == "node_modules":
        # The manifest itself must supply the git evidence: a tracked README
        # beside an installed, untracked package.json is not a project.
        if "package.json" not in tracked:
            return False
        # ...and the project must be one nobody is working on. Taking a
        # dependency tree out of a live checkout costs a reinstall and a test
        # run that reads as a code regression, and no error is raised anywhere:
        # the cleaner reports success and so does the broken caller.
        window = _dormant_days()
        age = _head_age_days(parent, cache)
        if age is None or age < window:
            return False
        return not _worked_on_recently(parent, window, cache)
    if name == "__pycache__" or name.endswith(".pyc"):
        return _bytecode_is_regenerable(name, parent, tracked)
    # .mypy_cache / .pytest_cache are tool caches, not compiled artefacts:
    # tracked Python source or a tracked project file is the right evidence.
    return bool(tracked & PY_PROJECT_FILES) or any(n.endswith(".py") for n in tracked)


_BUDGET_KEYS = (_SPENT_KEY, _WALK_SPENT_KEY)


def new_recheck_budget() -> dict:
    """Time spent by the cleaner's rechecks, shared across one whole clean."""
    return {key: 0.0 for key in _BUDGET_KEYS}


def still_project_junk(name: str, parent: str, budget: dict | None = None) -> bool:
    """Ask the whole question again, from nothing — for the cleaner, just before
    it deletes. A fresh cache means no answer from the scan (which may be hours
    old, or cached by another package in the same repository) is reused: git's
    status, the commit age and the local mtimes are all read again. Anything
    git cannot answer now is a decline, like everywhere else in this module.

    Only the answers are fresh: the time spent is charged to `budget`, so a
    monorepo with many packages cannot repeat a slow walk once per package.
    An exhausted budget is a decline."""
    cache = _new_cache()
    if budget is not None:
        for key in _BUDGET_KEYS:
            cache[key] = budget.get(key, 0.0)
    try:
        return _is_project_junk(name, parent, cache)
    finally:
        if budget is not None:
            for key in _BUDGET_KEYS:
                budget[key] = cache.get(key, 0.0)


def _scan_path(base: str, items: list, cache: dict | None = None) -> None:
    if not os.path.isdir(base) or is_in_trash(base):
        return
    git_cache: dict = _new_cache() if cache is None else cache
    for dirpath, dirnames, filenames in os.walk(base, topdown=True):
        # Never descend into a trash folder — its contents are already deleted.
        for d in list(dirnames):
            if d in TRASH_DIR_NAMES:
                dirnames.remove(d)
        for d in list(dirnames):
            if d in TARGET_DIRS:
                full = os.path.join(dirpath, d)
                dirnames.remove(d)  # don't recurse into it
                if not is_removable(full):
                    continue
                # Read BEFORE the decision, never after. _dir_size() walks the
                # whole tree, so an install finishing during that walk would
                # otherwise be recorded as the very state the cleaner checks
                # against — and the race would close itself invisibly.
                try:
                    seen_at = os.path.getmtime(full)
                except OSError:
                    continue
                if not _is_project_junk(d, dirpath, git_cache):
                    continue
                size = _dir_size(full)
                # Only node_modules: a re-check that refuses a directory
                # someone has touched is worth an npm install, not worth
                # deferring a __pycache__ that costs a second to rebuild.
                # `recheck_parent` tells the cleaner to re-ask the activity
                # question itself; the scan's cached answer is not good enough.
                meta = ({"mtime": seen_at, "recheck_parent": dirpath}
                        if d == "node_modules" else None)
                items.append(
                    make_item(full, size, f"{d} ({os.path.basename(dirpath)})", meta)
                )
        for f in filenames:
            if os.path.splitext(f)[1] in TARGET_EXTS:
                fp = os.path.join(dirpath, f)
                if not is_removable(fp):
                    continue
                if not _is_project_junk(f, dirpath, git_cache):
                    continue
                try:
                    items.append(make_item(fp, os.path.getsize(fp), f))
                except OSError:
                    pass


def scan() -> dict:
    items = []
    git_cache = _new_cache()  # one budget for the whole scan, not one per root
    for path in cfg.get("dev_scan_paths") or ["~/"]:
        _scan_path(os.path.expanduser(path), items, git_cache)
    static_paths = [p for p in (XCODE_DERIVED, PIP_CACHE, NPM_CACHE) if os.path.isdir(p)]
    open_names = open_file_names() if static_paths else []
    in_use = 0
    for static_path in static_paths:
        if is_in_use(static_path, open_names):
            in_use += 1
        else:
            size = _dir_size(static_path)
            if size > 0:
                items.append(make_item(static_path, size, os.path.basename(static_path),
                                       {"skip_if_open": True}))
    total = sum(i["size_bytes"] for i in items)
    size_gb = total / (1024 ** 3)
    suggestion = f"Remove {len(items)} dev artefacts ({size_gb:.1f} GB)"
    degraded = git_cache.get(_DEGRADED_KEY, 0)
    if degraded:
        # Fail-closed selection is silent by design; say so, or an incomplete
        # scan is indistinguishable from a clean machine.
        suggestion += (
            f" — incomplete: git could not be consulted for {degraded}"
            " directories, so some project junk was not offered"
        )
    if open_names is None:
        suggestion += (
            " — incomplete: open files could not be read, so"
            f" {len(static_paths)} tool cache folder(s) were not offered"
        )
    elif in_use:
        suggestion += f" ({in_use} in use by a running program, left out)"
    return make_result(
        "Dev Junk",
        "safe",
        action="trash",
        suggestion=suggestion,
        items=items,
    )
