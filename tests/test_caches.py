import os
import pytest
from unittest.mock import patch
from modules.caches import scan

def test_scan_finds_cache_dirs(tmp_path):
    user_cache = tmp_path / "UserCache"
    app_dir = user_cache / "com.example.app"
    app_dir.mkdir(parents=True)
    (app_dir / "cache.db").write_bytes(b"x" * 1024)

    with patch("modules.caches.USER_CACHE_DIR", str(user_cache)), \
         patch("modules.caches.SYS_CACHE_DIR", str(tmp_path / "SysCache")):
        result = scan()

    assert result["category"] == "Caches"
    assert result["risk"] == "safe"
    assert result["action"] == "trash"
    assert len(result["items"]) >= 1
    assert result["total_size_bytes"] >= 1024

def test_scan_empty_cache(tmp_path):
    with patch("modules.caches.USER_CACHE_DIR", str(tmp_path / "empty")), \
         patch("modules.caches.SYS_CACHE_DIR", str(tmp_path / "empty2")):
        result = scan()
    assert result["total_size_bytes"] == 0
    assert result["items"] == []

def test_scan_groups_by_app(tmp_path):
    user_cache = tmp_path / "UserCache"
    (user_cache / "com.example.app").mkdir(parents=True)
    (user_cache / "com.example.app" / "a.bin").write_bytes(b"x" * 512)
    (user_cache / "com.example.app" / "b.bin").write_bytes(b"x" * 512)

    with patch("modules.caches.USER_CACHE_DIR", str(user_cache)), \
         patch("modules.caches.SYS_CACHE_DIR", str(tmp_path / "sys")):
        result = scan()

    # com.example.app should appear as one item (the directory)
    labels = [i["label"] for i in result["items"]]
    assert "com.example.app" in labels

@pytest.mark.parametrize("name", ["ms-playwright", "ms-playwright-mcp", "ms-playwright-go", "MS-PLAYWRIGHT-beta", "Cypress", "cypress"])
def test_scan_never_offers_installed_tool_binaries(tmp_path, name):
    user_cache = tmp_path / "UserCache"
    sys_cache = tmp_path / "SysCache"
    for base in (user_cache, sys_cache):
        (base / name / "chromium-1208").mkdir(parents=True)
        (base / name / "chromium-1208" / "chrome").write_bytes(b"x" * 4096)
        (base / "com.example.app").mkdir(parents=True)
        (base / "com.example.app" / "cache.db").write_bytes(b"x" * 1024)

    with patch("modules.caches.USER_CACHE_DIR", str(user_cache)), \
         patch("modules.caches.SYS_CACHE_DIR", str(sys_cache)):
        result = scan()

    labels = [i["label"] for i in result["items"]]
    assert name not in labels
    assert labels.count("com.example.app") == 2
    assert result["total_size_bytes"] == 2048

def test_scan_still_offers_tool_caches_that_refetch(tmp_path):
    user_cache = tmp_path / "UserCache"
    names = ["pip", "Homebrew", "pnpm", "node-gyp", "deno"]
    for name in names:
        (user_cache / name).mkdir(parents=True)
        (user_cache / name / "blob").write_bytes(b"x" * 256)

    with patch("modules.caches.USER_CACHE_DIR", str(user_cache)), \
         patch("modules.caches.SYS_CACHE_DIR", str(tmp_path / "SysCache")):
        result = scan()

    assert sorted(i["label"] for i in result["items"]) == sorted(names)


@pytest.fixture
def held_cache(tmp_path):
    """Two cache folders, one with a file a live process (this one) holds open."""
    user_cache = tmp_path / "UserCache"
    for name in ("com.example.busy", "com.example.idle"):
        (user_cache / name).mkdir(parents=True)
        (user_cache / name / "cache.db").write_bytes(b"x" * 1024)
    with open(user_cache / "com.example.busy" / "cache.db", "rb") as held:
        yield user_cache, held


def test_scan_leaves_out_a_cache_folder_a_running_program_has_open(held_cache, tmp_path):
    user_cache, _ = held_cache
    with patch("modules.caches.USER_CACHE_DIR", str(user_cache)), \
         patch("modules.caches.SYS_CACHE_DIR", str(tmp_path / "SysCache")):
        result = scan()

    assert [i["label"] for i in result["items"]] == ["com.example.idle"]
    assert "1 in use" in result["suggestion"]


def test_scan_offers_nothing_when_open_files_cannot_be_read(tmp_path):
    user_cache = tmp_path / "UserCache"
    (user_cache / "com.example.app").mkdir(parents=True)
    (user_cache / "com.example.app" / "cache.db").write_bytes(b"x" * 1024)
    with patch("modules.caches.USER_CACHE_DIR", str(user_cache)), \
         patch("modules.caches.SYS_CACHE_DIR", str(tmp_path / "SysCache")), \
         patch("modules.caches.open_file_names", return_value=None):
        result = scan()

    assert result["items"] == []
    assert "could not be read" in result["suggestion"]


def test_clean_skips_a_cache_folder_opened_after_the_scan(tmp_path):
    from cleaner import clean_items
    user_cache = tmp_path / "UserCache"
    for name in ("com.example.busy", "com.example.idle"):
        (user_cache / name).mkdir(parents=True)
        (user_cache / name / "cache.db").write_bytes(b"x" * 1024)
    with patch("modules.caches.USER_CACHE_DIR", str(user_cache)), \
         patch("modules.caches.SYS_CACHE_DIR", str(tmp_path / "SysCache")):
        items = scan()["items"]
    assert len(items) == 2

    with open(user_cache / "com.example.busy" / "cache.db", "rb"), \
         patch("cleaner.send2trash") as trash:
        result = clean_items(items)

    trash.assert_called_once_with(str(user_cache / "com.example.idle"))
    assert result.moved == 1
    assert result.skipped == 1
    assert result.in_use_paths == [str(user_cache / "com.example.busy")]
    assert result.changed_paths == []


def test_clean_leaves_a_cache_folder_alone_when_open_files_cannot_be_read(tmp_path):
    from cleaner import clean_items
    from modules.base import make_item
    folder = tmp_path / "com.example.app"
    folder.mkdir()
    (folder / "cache.db").write_bytes(b"x" * 16)
    with patch("cleaner.open_file_names", return_value=None), patch("cleaner.send2trash") as trash:
        result = clean_items([make_item(str(folder), 16, "com.example.app", {"skip_if_open": True})])
    trash.assert_not_called()
    assert result.skipped == 1
    assert (result.in_use_paths, result.changed_paths) == ([str(folder)], [])


def test_open_file_names_never_touches_the_paths_other_programs_have_open():
    """A stat of a file on a stalled network share never returns, and cannot be killed."""
    import subprocess
    from modules.base import open_file_names
    listing = b"".join(b"n%s\n" % p for p in (
        b"/Volumes/dead-share/Photos/a.jpg", b"/tmp/x.sock", b"/var/run/y", b"/etc/hosts",
        b"/private/tmp/z", b"/variant/file"))
    run = subprocess.CompletedProcess([], 0, stdout=listing, stderr=b"")
    touched = AssertionError("open_file_names touched the file system")
    with patch("modules.base.subprocess.run", return_value=run) as lsof, \
         patch("os.lstat", side_effect=touched), patch("os.stat", side_effect=touched), \
         patch("os.readlink", side_effect=touched):
        names = open_file_names()
    # the conftest narrowing only works if the command is read from base.LSOF
    assert lsof.call_args[0][0][-3:] == ["-a", "-p", str(os.getpid())]
    assert names == sorted([
        "/Volumes/dead-share/Photos/a.jpg", "/private/tmp/x.sock", "/private/var/run/y",
        "/private/etc/hosts", "/private/tmp/z", "/variant/file"])


def test_a_failed_lsof_run_is_unknown_not_a_partial_answer():
    import subprocess
    from modules.base import open_file_names
    partial = subprocess.CompletedProcess([], 1, stdout=b"n/tmp/some/file\n", stderr=b"")
    with patch("modules.base.subprocess.run", return_value=partial):
        assert open_file_names() is None
    whole = subprocess.CompletedProcess([], 0, stdout=b"n/tmp/some/file\n", stderr=b"")
    with patch("modules.base.subprocess.run", return_value=whole):
        assert open_file_names() == [os.path.realpath("/tmp/some/file")]
