"""Emptying old Trash deletes for good, so a Trash folder that is a link is never followed."""
import os
import time
from datetime import datetime

import pytest

import cleaner
import storage_watch as sw
from cleaner import clean_items, empty_trash
from modules import base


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

    def swap_then_size(name, dir_fd):
        trash.rename(aside)
        trash.symlink_to(documents)
        return real_size(name, dir_fd)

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


def _backdate(path):
    os.utime(path, (time.time() - 100 * 86400,) * 2)


def test_a_trash_swapped_for_another_folder_keeps_what_was_binned_today(
        tmp_path, monkeypatch, binned_when_modified):
    """An old namesake at the same path must not vouch for the file really being deleted."""
    trash = tmp_path / "trash"
    trash.mkdir()
    (trash / "report.docx").write_bytes(b"binned today")
    namesake = tmp_path / "namesake"
    namesake.mkdir()
    (namesake / "report.docx").write_bytes(b"x")
    _backdate(namesake / "report.docx")
    real_open = cleaner._open_trash

    def open_then_swap(path):
        handle = real_open(path)
        trash.rename(tmp_path / "aside")
        namesake.rename(trash)
        return handle

    monkeypatch.setattr(cleaner, "_open_trash", open_then_swap)

    assert empty_trash(str(trash), 7) == (0, 0, 0)
    assert (tmp_path / "aside" / "report.docx").read_bytes() == b"binned today"


def test_a_trashes_swapped_for_a_link_just_before_opening_is_not_followed(
        tmp_path, monkeypatch, binned_when_modified):
    victim = tmp_path / "victim"
    (victim / "501").mkdir(parents=True)
    (victim / "501" / "tax-return").write_bytes(b"x")
    _backdate(victim / "501" / "tax-return")
    trashes = tmp_path / "volume" / ".Trashes"
    (trashes / "501").mkdir(parents=True)
    real_open = os.open
    swapped: list = []

    def swap_then_open(path, flags, *args, **kwargs):
        if not swapped:
            swapped.append(True)
            trashes.rename(tmp_path / "aside")
            trashes.symlink_to(victim)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(cleaner.os, "open", swap_then_open)
    failures: list = []

    assert empty_trash(str(trashes / "501"), 7, failures) == (0, 0, 1)
    assert os.listdir(victim / "501") == ["tax-return"]
    assert "link" in failures[0][1]


def test_a_volume_trash_whose_parent_cannot_be_listed_is_still_emptied(
        tmp_path, binned_when_modified):
    """A real .Trashes may be entered but not read."""
    trashes = tmp_path / "volume" / ".Trashes"
    (trashes / "501" / "folder").mkdir(parents=True)
    (trashes / "501" / "folder" / "a").write_bytes(b"x" * 4)
    _backdate(trashes / "501" / "folder" / "a")
    _backdate(trashes / "501" / "folder")
    trashes.chmod(0o333)
    try:
        assert empty_trash(str(trashes / "501"), 7) == (1, 4, 0)
    finally:
        trashes.chmod(0o755)


@pytest.mark.parametrize("kind", ["file", "folder"])
def test_a_namesake_arriving_after_the_last_check_is_not_deleted(
        tmp_path, monkeypatch, binned_when_modified, kind):
    trash = tmp_path / "trash"
    trash.mkdir()
    entry = trash / "report"

    def make(content: bytes) -> None:
        if kind == "folder":
            entry.mkdir()
            (entry / "inside").write_bytes(content)
        else:
            entry.write_bytes(content)

    make(b"old")
    for path in [*entry.rglob("*"), entry]:
        _backdate(path)
    real_check = cleaner.binned_before
    checks: list = []

    def check_then_replace(*args):
        answer = real_check(*args)
        checks.append(answer)
        if len(checks) == 2:  # the last check before deleting
            entry.rename(tmp_path / "put-back")
            make(b"binned just now")
        return answer

    monkeypatch.setattr(cleaner, "binned_before", check_then_replace)

    assert empty_trash(str(trash), 7) == (0, 0, 0)
    assert os.listdir(trash) == ["report"]
    kept = entry / "inside" if kind == "folder" else entry
    assert kept.read_bytes() == b"binned just now"


def test_giving_a_name_back_never_replaces_a_newer_arrival(tmp_path):
    (tmp_path / "claimed").write_bytes(b"first")
    (tmp_path / "report").write_bytes(b"second")
    handle = os.open(tmp_path, os.O_RDONLY)
    try:
        with pytest.raises(OSError, match="left in the Trash as claimed"):
            cleaner._give_back("claimed", "report", handle)
    finally:
        os.close(handle)
    assert (tmp_path / "claimed").read_bytes() == b"first"
    assert (tmp_path / "report").read_bytes() == b"second"


def test_the_binned_time_read_through_a_handle_matches_the_one_read_by_path(tmp_path):
    (tmp_path / "entry").write_bytes(b"x")
    handle = os.open(tmp_path, os.O_RDONLY)
    try:
        by_handle = base.added_time("entry", handle)
    finally:
        os.close(handle)
    assert by_handle is not None
    assert by_handle == base.added_time(str(tmp_path / "entry"))


def test_a_write_deep_inside_after_the_last_check_keeps_the_folder(
        tmp_path, monkeypatch, binned_when_modified):
    """The folder's own time does not move when a file inside it is rewritten."""
    trash = tmp_path / "trash"
    deep = trash / "project" / "sub"
    deep.mkdir(parents=True)
    (deep / "notes").write_bytes(b"old")
    for path in (deep / "notes", deep, deep.parent):
        _backdate(path)
    real_check = cleaner.binned_before
    checks: list = []

    def check_then_write(*args):
        answer = real_check(*args)
        checks.append(answer)
        if len(checks) == 2:
            (deep / "notes").write_bytes(b"just written")
        return answer

    monkeypatch.setattr(cleaner, "binned_before", check_then_write)

    assert empty_trash(str(trash), 7) == (0, 0, 0)
    assert os.listdir(trash) == ["project"]
    assert (deep / "notes").read_bytes() == b"just written"
