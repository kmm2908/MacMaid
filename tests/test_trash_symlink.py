"""Emptying old Trash deletes for good, so a Trash folder that is a link is never followed."""
import os
import time
from datetime import datetime

import pytest

import cleaner
import storage_watch as sw
from cleaner import clean_items, empty_trash


@pytest.fixture
def documents(tmp_path, binned_when_modified):
    """A folder of old files that is not a Trash."""
    folder = tmp_path / "Documents"
    folder.mkdir()
    (folder / "tax-return").write_bytes(b"x" * 10)
    os.utime(folder / "tax-return", (time.time() - 100 * 86400,) * 2)
    return folder


@pytest.fixture
def linked_trash(tmp_path, documents):
    """A volume whose .Trashes/<uid> is a link to those documents."""
    link = tmp_path / "volume" / ".Trashes" / "501"
    link.parent.mkdir(parents=True)
    link.symlink_to(documents)
    return link


@pytest.mark.parametrize("suffix", ["", os.sep])
def test_a_linked_trash_folder_is_not_emptied(linked_trash, documents, suffix):
    failures: list = []

    assert empty_trash(str(linked_trash) + suffix, 7, failures) == (0, 0, 1)
    assert os.listdir(documents) == ["tax-return"]
    assert "link" in failures[0][1]


def test_a_linked_parent_of_the_trash_folder_is_not_followed(tmp_path, documents):
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "501").mkdir(parents=True)
    documents.rename(elsewhere / "501" / "Documents")
    old = elsewhere / "501" / "Documents"
    os.utime(old, (time.time() - 100 * 86400,) * 2)
    (tmp_path / "volume").mkdir()
    (tmp_path / "volume" / ".Trashes").symlink_to(elsewhere)

    removed, _, errors = empty_trash(str(tmp_path / "volume" / ".Trashes" / "501"), 7)

    assert (removed, errors) == (0, 1)
    assert os.listdir(old) == ["tax-return"]


def test_the_cleaner_reports_a_linked_trash_and_deletes_nothing(linked_trash, documents):
    result = clean_items([{"path": str(linked_trash), "action": "empty-trash", "size_bytes": 10}])

    assert result.moved == 0 and result.errors == 1
    assert os.listdir(documents) == ["tax-return"]


def test_the_hourly_check_logs_a_linked_trash_and_deletes_nothing(
        linked_trash, documents, tmp_path, monkeypatch):
    monkeypatch.setattr(sw, "trash_dirs", lambda unlisted=None: [str(linked_trash)])
    monkeypatch.setattr(sw, "TRASH_STATE_PATH", tmp_path / "trash-state.json")
    monkeypatch.setattr(sw.cleaner, "ERROR_LOG_PATH", tmp_path / "error.log")
    monkeypatch.setattr(sw.history, "HISTORY_PATH", str(tmp_path / "history.json"))

    result = sw.empty_old_trash(datetime(2026, 11, 5, 9))

    assert result.moved == 0 and result.errors == 1
    assert os.listdir(documents) == ["tax-return"]
    assert f"{linked_trash}\t" in (tmp_path / "error.log").read_text()


def test_a_trash_swapped_for_a_link_while_being_emptied_deletes_only_trash(
        tmp_path, documents, monkeypatch):
    trash = tmp_path / "trash"
    trash.mkdir()
    (trash / "tax-return").write_bytes(b"binned")
    os.utime(trash / "tax-return", (time.time() - 100 * 86400,) * 2)
    aside = tmp_path / "aside"
    real_size = cleaner._entry_size

    def swap_then_size(path):
        trash.rename(aside)
        trash.symlink_to(documents)
        return real_size(path)

    monkeypatch.setattr(cleaner, "_entry_size", swap_then_size)

    assert empty_trash(str(trash), 7)[0] == 1
    assert os.listdir(documents) == ["tax-return"]
    assert os.listdir(aside) == []


def test_a_trash_that_cannot_be_looked_up_is_reported(tmp_path):
    locked = tmp_path / "locked"
    (locked / "trash").mkdir(parents=True)
    locked.chmod(0o000)
    failures: list = []
    try:
        assert empty_trash(str(locked / "trash"), 7, failures) == (0, 0, 1)
    finally:
        locked.chmod(0o755)
    assert failures[0][0] == str(locked / "trash")
