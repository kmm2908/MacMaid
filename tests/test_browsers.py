from unittest.mock import patch
from modules.browsers import scan

def test_scan_finds_browser_caches(tmp_path):
    safari = tmp_path / "Safari"
    safari.mkdir()
    (safari / "cache.db").write_bytes(b"x" * 2048)

    browser_dirs = {
        "Safari": str(safari),
        "Chrome": str(tmp_path / "Chrome"),
        "Firefox": str(tmp_path / "Firefox"),
    }
    with patch("modules.browsers.BROWSER_CACHE_DIRS", browser_dirs):
        result = scan()

    assert result["category"] == "Browser Caches"
    assert result["risk"] == "safe"
    assert any("Safari" in i["label"] for i in result["items"])
    assert result["total_size_bytes"] >= 2048

def test_scan_no_browser_caches(tmp_path):
    browser_dirs = {
        "Safari": str(tmp_path / "no_safari"),
        "Chrome": str(tmp_path / "no_chrome"),
        "Firefox": str(tmp_path / "no_firefox"),
    }
    with patch("modules.browsers.BROWSER_CACHE_DIRS", browser_dirs):
        result = scan()
    assert result["items"] == []
    assert result["total_size_bytes"] == 0


def test_scan_leaves_out_a_browser_cache_a_running_program_has_open(tmp_path):
    busy, idle = tmp_path / "Safari", tmp_path / "Chrome"
    for d in (busy, idle):
        d.mkdir()
        (d / "cache.db").write_bytes(b"x" * 2048)
    browser_dirs = {"Safari": str(busy), "Chrome": str(idle), "Firefox": str(tmp_path / "Firefox")}
    with patch("modules.browsers.BROWSER_CACHE_DIRS", browser_dirs), open(busy / "cache.db", "rb"):
        result = scan()

    assert [i["label"] for i in result["items"]] == ["Chrome Cache"]
    assert result["items"][0]["meta"] == {"skip_if_open": True}
    assert "1 in use" in result["suggestion"]


def test_scan_that_cannot_read_open_files_says_so_and_claims_nothing_is_in_use(tmp_path):
    safari = tmp_path / "Safari"
    safari.mkdir()
    (safari / "cache.db").write_bytes(b"x" * 2048)
    browser_dirs = {"Safari": str(safari)}
    with patch("modules.browsers.BROWSER_CACHE_DIRS", browser_dirs), \
         patch("modules.browsers.open_file_names", return_value=None):
        result = scan()

    assert result["items"] == []
    assert "open files could not be read" in result["suggestion"]
    assert "in use" not in result["suggestion"]
