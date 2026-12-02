import os
from modules.base import make_result, make_item, is_removable, open_file_names, is_in_use

USER_CACHE_DIR = os.path.expanduser("~/Library/Caches")
SYS_CACHE_DIR = "/Library/Caches"

# Installed tool binaries that live under Caches but are not rebuilt on demand: a missing one
# fails the tool until someone reinstalls a version-matched copy. Case-insensitive prefixes, so
# every Playwright binding (ms-playwright-mcp, ms-playwright-go, …) is covered.
PROTECTED_PREFIXES = ("ms-playwright", "cypress")


def _dir_size(path: str) -> int:
    total = 0
    try:
        for dirpath, _, filenames in os.walk(path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                try:
                    total += os.path.getsize(fp)
                except OSError:
                    pass
    except OSError:
        pass
    return total


def _scan_cache_dir(base: str, open_names: list[str] | None, in_use: list[str]) -> list[dict]:
    items = []
    if not os.path.isdir(base):
        return items
    try:
        for name in os.listdir(base):
            if name.casefold().startswith(PROTECTED_PREFIXES):
                continue
            full = os.path.join(base, name)
            if not is_removable(full):
                continue  # root-owned /Library/Caches entries fail on every run
            if is_in_use(full, open_names):
                in_use.append(name)
                continue
            size = _dir_size(full) if os.path.isdir(full) else 0
            try:
                size = size or os.path.getsize(full)
            except OSError:
                continue
            if size > 0:
                items.append(make_item(full, size, name, {"skip_if_open": True}))
    except OSError:
        pass
    return items


def scan() -> dict:
    open_names = open_file_names()
    in_use: list[str] = []
    items = _scan_cache_dir(USER_CACHE_DIR, open_names, in_use) + _scan_cache_dir(SYS_CACHE_DIR, open_names, in_use)
    total = sum(i["size_bytes"] for i in items)
    size_gb = total / (1024 ** 3)
    note = ""
    if open_names is None:
        note = " — open files could not be read, so nothing is offered"
    elif in_use:
        note = f" ({len(in_use)} in use by a running program, left out)"
    return make_result(
        "Caches",
        "safe",
        action="trash",
        suggestion=f"Clear {size_gb:.1f} GB of app caches (safe to remove — apps rebuild them){note}",
        items=items,
    )
