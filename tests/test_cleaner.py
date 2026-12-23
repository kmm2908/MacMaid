import os
import tempfile
from unittest.mock import patch, MagicMock
import pytest
import cleaner
from cleaner import clean_items, CleanResult

def test_clean_items_moves_to_trash(tmp_path):
    f = tmp_path / "junk.log"
    f.write_text("junk")
    items = [{"path": str(f), "size_bytes": 4, "label": "junk.log", "meta": {}}]
    with patch("cleaner.send2trash") as mock_trash:
        result = clean_items(items, permanent=False)
    mock_trash.assert_called_once_with(str(f))
    assert result.moved == 1
    assert result.errors == 0
    assert result.bytes_freed == 4

def test_clean_items_permanent_delete(tmp_path):
    f = tmp_path / "junk.log"
    f.write_text("junk")
    items = [{"path": str(f), "size_bytes": 4, "label": "junk.log", "meta": {}}]
    result = clean_items(items, permanent=True)
    assert not f.exists()
    assert result.moved == 1
    assert result.errors == 0

def test_clean_items_missing_file_counts_as_error():
    items = [{"path": "/nonexistent/file.txt", "size_bytes": 0, "label": "x", "meta": {}}]
    result = clean_items(items, permanent=False)
    assert result.errors == 1
    assert result.moved == 0

def test_clean_items_empty_list():
    result = clean_items([], permanent=False)
    assert result.moved == 0
    assert result.errors == 0
    assert result.bytes_freed == 0


def test_a_directory_written_to_since_the_scan_is_not_cleaned(tmp_path):
    """The scan and the clean are different moments — seconds apart unattended,
    hours apart behind the review UI. A dependency tree that has been installed
    into since it was judged is in use, and deleting it raises no error
    anywhere, so the recorded mtime is re-checked at the last opportunity."""
    nm = tmp_path / "node_modules"
    (nm / "dep").mkdir(parents=True)
    scanned_at = os.path.getmtime(nm)
    items = [{"path": str(nm), "size_bytes": 10, "label": "node_modules",
              "meta": {"mtime": scanned_at}}]
    (nm / "arrived-after-the-scan").write_text("x")

    with patch("cleaner.send2trash") as mock_trash:
        result = clean_items(items, permanent=False)

    mock_trash.assert_not_called()
    assert nm.exists()
    assert result.skipped == 1
    assert result.moved == 0
    assert result.errors == 0


def test_an_untouched_directory_is_still_cleaned(tmp_path):
    """The control: the re-check must not refuse everything."""
    nm = tmp_path / "node_modules"
    (nm / "dep").mkdir(parents=True)
    items = [{"path": str(nm), "size_bytes": 10, "label": "node_modules",
              "meta": {"mtime": os.path.getmtime(nm)}}]

    with patch("cleaner.send2trash") as mock_trash:
        result = clean_items(items, permanent=False)

    mock_trash.assert_called_once_with(str(nm))
    assert result.moved == 1
    assert result.skipped == 0


def test_a_change_deep_inside_is_not_detected_and_that_is_the_documented_limit(tmp_path):
    """Pinned so the limit is stated rather than assumed: a directory's mtime
    moves when an entry is added or removed in it, not when a file three levels
    down is rewritten. The re-check catches an install; the dormancy rule in
    dev_junk is what catches a project still being worked on."""
    nm = tmp_path / "node_modules"
    deep = nm / "pkg" / "lib"
    deep.mkdir(parents=True)
    (deep / "index.js").write_text("original")
    items = [{"path": str(nm), "size_bytes": 10, "label": "node_modules",
              "meta": {"mtime": os.path.getmtime(nm)}}]
    (deep / "index.js").write_text("rewritten in place")

    with patch("cleaner.send2trash") as mock_trash:
        result = clean_items(items, permanent=False)

    mock_trash.assert_called_once_with(str(nm))
    assert result.moved == 1
    assert result.changed_paths == []


def test_a_changed_directory_is_named_not_just_counted(tmp_path):
    """The report says 'duplicate or already-covered' for an ordinary skip; a
    path left alone because it changed is a different thing and has to read
    like one."""
    nm = tmp_path / "node_modules"
    (nm / "dep").mkdir(parents=True)
    items = [{"path": str(nm), "size_bytes": 10, "label": "node_modules",
              "meta": {"mtime": os.path.getmtime(nm)}}]
    (nm / "new").write_text("x")

    with patch("cleaner.send2trash"):
        result = clean_items(items, permanent=False)

    assert result.changed_paths == [str(nm)]


@pytest.mark.parametrize("module_name, attr", [("mail", "MAIL_DIR"), ("ios_backups", "BACKUP_DIR")])
@pytest.mark.parametrize("change", [None, "rewrite deep file", "add deep file"])
def test_mail_and_backup_folders_changed_since_the_scan_are_left_alone(
        tmp_path, monkeypatch, module_name, attr, change):
    import importlib
    module = importlib.import_module(f"modules.{module_name}")
    deep = tmp_path / "root" / "item" / "a" / "b"
    deep.mkdir(parents=True)
    old = deep / "old.bin"
    old.write_bytes(b"x")
    for path in [old, deep, deep.parent, deep.parent.parent, deep.parent.parent.parent]:
        os.utime(path, (1_000_000, 1_000_000))
    monkeypatch.setattr(module, attr, str(tmp_path / "root"))
    items = module.scan()["items"]
    if change == "rewrite deep file":
        old.write_bytes(b"newer")
    elif change == "add deep file":
        (deep / "new.bin").write_bytes(b"y")

    result = cleaner.clean_items(items)

    assert os.path.exists(items[0]["path"]) is (change is not None)
    assert result.changed_paths == ([] if change is None else [items[0]["path"]])


def test_a_failed_trash_emptying_names_what_could_not_be_removed(tmp_path, monkeypatch,
                                                                binned_when_modified):
    import os
    import cleaner
    stuck = tmp_path / "stuck.bin"
    stuck.write_bytes(b"x")
    os.utime(stuck, (0, 0))

    def refuse(path, **kwargs):
        raise PermissionError("Operation not permitted")

    monkeypatch.setattr(cleaner.os, "remove", refuse)
    result = cleaner.clean_items([{"path": str(tmp_path), "action": "empty-trash"}])

    assert result.errors == 1
    assert result.error_paths == [(str(stuck), "Operation not permitted")]


def test_a_dependency_tree_whose_project_cannot_be_rechecked_is_left_alone(tmp_path):
    """An item that asked for a fresh activity check is refused when the check
    cannot be answered — here a parent that is no repository at all."""
    nm = tmp_path / "node_modules"
    (nm / "dep").mkdir(parents=True)
    items = [{"path": str(nm), "size_bytes": 10, "label": "node_modules",
              "meta": {"mtime": os.path.getmtime(nm),
                       "recheck_parent": str(tmp_path)}}]

    with patch("cleaner.send2trash") as trash:
        result = clean_items(items, permanent=False)

    assert result.moved == 0
    assert result.changed_paths == [str(nm)]
    trash.assert_not_called()


def test_exclusive_bytes_counts_a_plain_file_once_and_a_hard_linked_one_as_nothing(tmp_path):
    (tmp_path / "plain").write_bytes(b"x" * 8192)
    (tmp_path / "linked").write_bytes(b"x" * 8192)
    os.link(tmp_path / "linked", tmp_path / "linked2")
    fd = os.open(tmp_path, os.O_RDONLY)
    try:
        assert cleaner._exclusive_bytes("linked", fd) == 0
        assert cleaner._exclusive_bytes("plain", fd) in (0, 8192)
    finally:
        os.close(fd)


def test_trash_entries_records_the_bytes_deleting_an_entry_frees(tmp_path):
    (tmp_path / "big").mkdir()
    (tmp_path / "big" / "f").write_bytes(b"x" * 8192)
    found, complete = cleaner.trash_entries(str(tmp_path), 0)
    assert complete and [e.name for e in found] == ["big"]
    assert found[0].exclusive in (0, None) or found[0].exclusive <= found[0].size


@pytest.mark.parametrize("target", ["plain", "folder/nested"])
def test_a_hard_link_made_after_the_exclusive_measure_marks_the_entry_incomplete(tmp_path, monkeypatch, target):
    """A new link moves no mtime, yet deleting the entry then frees nothing."""
    trash = tmp_path / "trash"
    (trash / "folder").mkdir(parents=True)
    (trash / target).write_bytes(b"x" * 8192)
    real = cleaner._exclusive_bytes

    def measured_then_linked(name, fd, deadline=None):
        size = real(name, fd, deadline)
        if name == target.split("/")[0] and not (tmp_path / "other-name").exists():
            os.link(trash / target, tmp_path / "other-name")
        return size

    monkeypatch.setattr(cleaner, "private_size", lambda path, dir_fd=None: 8192)
    monkeypatch.setattr(cleaner, "_exclusive_bytes", measured_then_linked)
    found, complete = cleaner.trash_entries(str(trash), 0)
    assert not complete
    assert {e.name: e.exclusive for e in found}[target.split("/")[0]] is None


def test_a_clone_made_between_the_exclusive_measures_marks_the_entry_incomplete(tmp_path, monkeypatch):
    """A clone leaves the link count at one; only the private size drops."""
    (tmp_path / "plain").write_bytes(b"x" * 8192)
    sizes = iter([8192, 0])
    monkeypatch.setattr(cleaner, "private_size", lambda path, dir_fd=None: next(sizes))
    found, complete = cleaner.trash_entries(str(tmp_path), 0)
    assert not complete
    assert found[0].exclusive is None
