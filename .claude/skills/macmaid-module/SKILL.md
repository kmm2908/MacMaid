---
name: macmaid-module
description: Use when adding a new scan module to MacMaid, implementing a new category of Mac cleanup, or following the module contract for scan/result/test structure.
---

# MacMaid Module Pattern

## Overview

Every MacMaid scan module follows the same contract: expose `scan() -> dict` returning a result from `make_result()`. Register in the `MODULES` dict in `main.py`. Write one test file per module in `tests/`.

## Module Contract

```python
from base import make_result, make_item

def scan() -> dict:
    cfg = cfg.get('module_name', {})  # always read config inside scan(), never at module level
    items = []
    
    # ... find items ...
    items.append(make_item(
        path="/path/to/thing",
        size=1024,           # bytes
        label="Display name",
        detail="Extra info"  # optional
    ))
    
    return make_result(
        risk="safe",         # "safe" | "review" | "inform-only"
        action="trash",      # "trash" | "empty-trash" | "none"
        items=items,
        summary="Found N items (X MB)"
    )
```

## Risk + Action Combinations

| risk | action | Meaning |
|------|--------|---------|
| `"safe"` | `"trash"` | Auto-clean in unattended mode |
| `"review"` | `"trash"` | Show in browser UI for user decision |
| `"inform-only"` | `"none"` | Report only, never delete |
| `"inform-only"` | `"empty-trash"` | Trigger `~/.Trash` empty (special case) |

## Registering the Module

In `main.py`, add to the `MODULES` dict:
```python
MODULES = {
    ...
    "module_name": {"label": "Human Label", "module": "modules.module_name"},
}
```

## Config Pattern

Users can disable/configure modules in `config.json`. Read inside `scan()`:
```python
def scan() -> dict:
    enabled = cfg.get('module_name', {}).get('enabled', True)
    if not enabled:
        return make_result(risk="inform-only", action="none", items=[], summary="Disabled")
```

**Critical:** Never read `cfg` at module level — it breaks tests that patch config.

## Test File Pattern

```python
# tests/test_module_name.py
import pytest
from unittest.mock import patch
from modules import module_name

def test_scan_returns_result():
    result = module_name.scan()
    assert result['risk'] in ('safe', 'review', 'inform-only')
    assert result['action'] in ('trash', 'empty-trash', 'none')
    assert isinstance(result['items'], list)

def test_scan_with_mock_data():
    with patch('modules.module_name.cfg.get') as mock_cfg:
        mock_cfg.return_value = {}
        result = module_name.scan()
        assert result is not None
```

Run tests: `/Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m pytest tests/test_module_name.py`

## Special Cases

- **Thermal module** (`thermal.py`): requires passwordless sudo — check with `_has_passwordless_sudo()` and return `inform-only` if unavailable
- **Cleaner integration**: `risk=review` modules surface in the browser UI; `risk=safe` are auto-cleaned in unattended mode
- **inform-only modules**: never passed to the cleaner; shown as info panels in the terminal report

## Common Mistakes

- Reading config at module level (breaks tests that can't patch it in time)
- Returning raw dicts instead of `make_result()` / `make_item()` (breaks reporter and cleaner integration)
- Forgetting to register in `MODULES` dict (module exists but never runs)
- Using `risk=safe` for anything that needs user review — it will be auto-deleted in unattended mode
