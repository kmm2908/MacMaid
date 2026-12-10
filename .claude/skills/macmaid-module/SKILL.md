---
name: macmaid-module
description: Use when adding a new scan module to MacMaid, implementing a new category of Mac cleanup, or following the module contract for scan/result/test structure.
---

# MacMaid Module Pattern

## Overview

Every MacMaid scan module follows the same contract: expose `scan() -> dict` returning a result from `make_result()`. Register it in `main.py`. Write one test file per module in `tests/`. The deletion rules in `CLAUDE.md` (Key Rules) apply to every new module.

## Module Contract

```python
# modules/module_name.py
import os
import time

import config as cfg
from modules.base import make_result, make_item, is_removable

ROOT = os.path.expanduser("~/Library/Example")


def scan() -> dict:
    min_days = cfg.get("old_file_days")  # always read config inside scan(), never at module level
    cutoff = time.time() - min_days * 86400
    items = []
    if os.path.isdir(ROOT):
        for entry in os.scandir(ROOT):
            try:
                if not entry.is_file(follow_symlinks=False) or not is_removable(entry.path):
                    continue
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue  # gone or unreadable since the listing: skip it, keep scanning
            if info.st_mtime < cutoff:  # the module's own rule
                items.append(make_item(
                    entry.path,
                    info.st_size,  # bytes
                    entry.name,
                    meta={},       # optional extra fields
                ))
    return make_result(
        "Example",          # category name shown to the user; no other module may use it
        "review",           # "safe" | "review" | "inform-only"
        action="trash",     # "trash" | "empty-trash" | "none"
        suggestion=f"Found {len(items)} files",
        items=items,
    )
```

## Risk + Action Combinations

| risk | action | Meaning |
|------|--------|---------|
| `"safe"` | `"trash"` | Cleaned automatically in unattended mode |
| `"safe"` | `"empty-trash"` | The Trash module only: permanent deletion of old Trash |
| `"review"` | `"trash"` | Shown in the browser page for the user to decide |
| `"inform-only"` | `"none"` | Report only, never delete |

Pass `action="none"` with `"inform-only"`; `make_result()` forces it, because the default is `"trash"`.

Category names must be unique across modules, written as literal strings: the browser keys its lists by category, so a second one replaces the first. `tests/test_base.py` checks this.

## Registering the Module

In `main.py`, add the module to the `from modules import (...)` line and its function to `MODULES`:

```python
MODULES = {
    ...
    "module_name": module_name.scan,
}
```

## Config

`main.py` skips a module switched off in `config.json` (`"modules": {"module_name": false}`), so `scan()` does not check this itself. To ship a module switched off, add it to `OPT_IN_MODULES` in `config.py`. The nightly LaunchAgent runs this checkout in place, so a new `safe` module that is on by default starts cleaning that night.

A new setting goes in `DEFAULTS` in `config.py` and in the key sets in `config_cli.py`.

## Test File Pattern

Point the module's root at `tmp_path` so a test never reads real folders.

```python
# tests/test_module_name.py
import os
import time
from unittest.mock import patch

from modules import module_name


def test_scan_offers_only_old_files(tmp_path):
    (tmp_path / "old.bin").write_text("data")
    (tmp_path / "recent.bin").write_text("data")
    long_ago = time.time() - 200 * 86400
    os.utime(tmp_path / "old.bin", (long_ago, long_ago))
    with patch("modules.module_name.ROOT", str(tmp_path)), \
         patch("modules.module_name.cfg.get", return_value=180):
        result = module_name.scan()
    assert (result["risk"], result["action"]) == ("review", "trash")
    assert [i["label"] for i in result["items"]] == ["old.bin"]


def test_scan_missing_root(tmp_path):
    with patch("modules.module_name.ROOT", str(tmp_path / "nope")), \
         patch("modules.module_name.cfg.get", return_value=180):
        assert module_name.scan()["items"] == []
```

Run tests: `/Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m pytest tests/test_module_name.py`

## Special Cases

- **Thermal module** (`thermal.py`): requires passwordless sudo — check with `_has_passwordless_sudo()` and return `inform-only` if unavailable
- **Review page**: a new `review` category gets Name/Path/Size; add to `COLS`/`NOTES`/`CONFIRMS` in `reviewer.py` for more
- **inform-only modules**: `action="none"`, so neither the browser nor a clean can delete their items

## Common Mistakes

- Reading config at module level (breaks tests that patch config)
- Returning raw dicts instead of `make_result()` / `make_item()` (breaks reporter and cleaner integration)
- Forgetting to register in `MODULES` (module exists but never runs)
- Using `risk=safe` for anything that needs user review — it will be cleaned in unattended mode
