"""Mail and device backups are left alone if anything inside changed since the scan."""
import json
import os
from unittest.mock import patch

import pytest

import cleaner
from modules import ios_backups, mail

REAL_MOVE = cleaner._move_to_trash  # taken before conftest swaps in a throwaway Trash

FUTURE = 1_900_000_000  # 2030: the newest mtime in the tree, whatever happens later
PAST = 1_700_000_000


def _mail_with_a_future_dated_file(tmp_path):
    root = tmp_path / "Mail"
    (root / "V10").mkdir(parents=True)
    for name, when in (("future.emlx", FUTURE), ("old.emlx", PAST)):
        (root / "V10" / name).write_bytes(b"x" * 100)
        os.utime(root / "V10" / name, (when, when))
    return root


def _scanned_item(root):
    with patch.object(mail, "MAIL_DIR", str(root)):
        result = mail.scan()
    # The review page cleans what it reads back from the saved results.
    return {**json.loads(json.dumps(result["items"][0])), "action": "trash"}


def _clean(item):
    with patch("cleaner._move_to_trash", wraps=cleaner._move_to_trash) as bin_it:
        return cleaner.clean_items([item]), bin_it


def test_an_untouched_tree_is_still_cleaned(tmp_path):
    item = _scanned_item(_mail_with_a_future_dated_file(tmp_path))
    result, bin_it = _clean(item)
    bin_it.assert_called_once_with(item["path"])
    assert result.moved == 1


def test_a_change_behind_a_future_dated_file_is_seen(tmp_path):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    os.utime(root / "V10" / "old.emlx", (PAST + 3600, PAST + 3600))
    result, bin_it = _clean(item)
    bin_it.assert_not_called()
    assert result.changed_paths == [str(root)]


def test_a_tree_that_can_no_longer_be_read_is_left_alone(tmp_path):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    (root / "V10").chmod(0)
    try:
        result, bin_it = _clean(item)
    finally:
        (root / "V10").chmod(0o755)
    bin_it.assert_not_called()
    assert result.changed_paths == [str(root)]


def test_results_saved_with_only_the_newest_mtime_are_left_alone(tmp_path):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = {"path": str(root), "size_bytes": 200, "label": "Mail", "action": "trash",
            "meta": {"tree_mtime": float(FUTURE)}}
    result, bin_it = _clean(item)
    bin_it.assert_not_called()
    assert result.changed_paths == [str(root)]


def test_a_mail_store_that_cannot_be_fully_read_is_not_offered_and_says_so(tmp_path):
    root = _mail_with_a_future_dated_file(tmp_path)
    (root / "locked").mkdir()
    (root / "locked").chmod(0)
    try:
        with patch.object(mail, "MAIL_DIR", str(root)):
            result = mail.scan()
    finally:
        (root / "locked").chmod(0o755)
    assert result["items"] == []
    assert "could not be read" in result["suggestion"]


def test_a_backup_that_cannot_be_fully_read_is_not_offered_and_is_counted(tmp_path):
    for name in ("good", "bad"):
        (tmp_path / name / "inner").mkdir(parents=True)
        (tmp_path / name / "inner" / "Manifest.db").write_bytes(b"x" * 100)
    (tmp_path / "bad" / "inner").chmod(0)
    try:
        with patch.object(ios_backups, "BACKUP_DIR", str(tmp_path)):
            result = ios_backups.scan()
    finally:
        (tmp_path / "bad" / "inner").chmod(0o755)
    assert [i["path"] for i in result["items"]] == [str(tmp_path / "good")]
    assert "1 backup(s) could not be read" in result["suggestion"]


def test_a_same_size_rewrite_with_the_old_time_put_back_is_seen(tmp_path):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    (root / "V10" / "old.emlx").write_bytes(b"y" * 100)
    os.utime(root / "V10" / "old.emlx", (PAST, PAST))
    result, bin_it = _clean(item)
    bin_it.assert_not_called()
    assert result.changed_paths == [str(root)]


def test_a_backup_folder_that_cannot_be_listed_says_so(tmp_path):
    tmp_path.joinpath("Backup").mkdir(mode=0)
    try:
        with patch.object(ios_backups, "BACKUP_DIR", str(tmp_path / "Backup")):
            result = ios_backups.scan()
    finally:
        tmp_path.joinpath("Backup").chmod(0o755)
    assert result["items"] == []
    assert "could not be read" in result["suggestion"]
    assert "0 backup(s)" not in result["suggestion"]


def test_an_unencodable_path_is_still_written_to_the_error_log(tmp_path):
    log = tmp_path / "error.log"
    with patch.object(cleaner, "ERROR_LOG_PATH", log):
        cleaner.log_errors(cleaner.CleanResult(errors=1, error_paths=[("/bad/\udcff", "refused")]))
    assert "refused" in log.read_text()


def test_a_file_added_to_a_folder_already_read_is_not_missed(tmp_path):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    real_walk, added = os.walk, []

    def walk_then_deliver(top, **kwargs):
        for step in real_walk(top, **kwargs):
            yield step
            if step[0].endswith("V10") and not added:  # that folder has now been read
                (root / "V10" / "new.emlx").write_bytes(b"new mail")
                added.append(True)

    with patch("os.walk", walk_then_deliver):
        result, bin_it = _clean(item)
    assert added
    bin_it.assert_not_called()
    assert result.changed_paths == [str(root)]


def test_mail_delivered_between_the_last_check_and_the_move_is_not_taken(tmp_path, monkeypatch):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    binned = tmp_path / "binned"

    def deliver_then_move(path):
        (root / "V10" / "new.emlx").write_bytes(b"new mail")
        os.rename(path, binned)
        return str(binned)

    monkeypatch.setattr(cleaner, "_move_to_trash", deliver_then_move)
    result = cleaner.clean_items([item])

    assert (root / "V10" / "new.emlx").read_bytes() == b"new mail"
    assert not binned.exists()
    assert (result.moved, result.bytes_freed, result.changed_paths) == (0, 0, [str(root)])


def test_a_tree_that_cannot_be_put_back_says_where_it_is(tmp_path, monkeypatch):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    binned = tmp_path / "binned"

    def deliver_move_and_recreate(path):
        (root / "V10" / "new.emlx").write_bytes(b"new mail")
        os.rename(path, binned)
        (root / "fresh").mkdir(parents=True)  # the mail service made a new folder
        return str(binned)

    monkeypatch.setattr(cleaner, "_move_to_trash", deliver_move_and_recreate)
    result = cleaner.clean_items([item])

    assert (binned / "V10" / "new.emlx").exists() and (root / "fresh").exists()
    assert (result.moved, result.errors) == (0, 1)
    assert str(binned) in result.error_paths[0][1]


@pytest.mark.parametrize("arrives", [False, True])
def test_permanent_mode_leaves_a_fingerprinted_tree_in_the_trash(
        tmp_path, monkeypatch, tree_trash, arrives):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    move = cleaner._move_to_trash

    def maybe_deliver_then_move(path):
        if arrives:
            (root / "V10" / "new.emlx").write_bytes(b"new mail")
        return move(path)

    monkeypatch.setattr(cleaner, "_move_to_trash", maybe_deliver_then_move)
    result = cleaner.clean_items([item], permanent=True)

    assert root.exists() is arrives
    assert (tree_trash / "Mail" / "V10" / "old.emlx").exists() is not arrives
    assert result.moved == (0 if arrives else 1)
    assert result.kept_paths == ([] if arrives else [str(root)])
    assert result.bytes_freed == 0  # it is still on the disk


def test_a_tree_moved_to_the_trash_normally_counts_as_before(tmp_path):
    result = cleaner.clean_items([_scanned_item(_mail_with_a_future_dated_file(tmp_path))])

    assert (result.moved, result.bytes_freed, result.kept_paths) == (1, 200, [])


def test_a_write_after_the_last_reading_survives_permanent_mode(tmp_path, monkeypatch, tree_trash):
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    real_state = cleaner.tree_state

    with open(root / "V10" / "old.emlx", "ab") as held:  # Mail has the file open
        def read_then_write(path):
            seen = real_state(path)
            if path != str(root):  # the reading taken after the move
                held.write(b"late")
                held.flush()
            return seen

        monkeypatch.setattr(cleaner, "tree_state", read_then_write)
        cleaner.clean_items([item], permanent=True)

    assert (tree_trash / "Mail" / "V10" / "old.emlx").read_bytes().endswith(b"late")


def test_a_refused_move_is_an_error(tmp_path):
    with pytest.raises(OSError):
        REAL_MOVE(str(tmp_path / "not there"))


def _move_after(tmp_path, monkeypatch, then):
    """Clean a scanned mail folder, running `then(root, binned)` as it is moved."""
    root = _mail_with_a_future_dated_file(tmp_path)
    item = _scanned_item(root)
    binned = tmp_path / "binned"

    def move(path):
        os.rename(path, binned)
        then(root, binned)
        return str(binned)

    monkeypatch.setattr(cleaner, "_move_to_trash", move)
    return root, binned, cleaner.clean_items([item])


def test_a_tree_unreadable_after_the_move_is_put_back(tmp_path, monkeypatch):
    root, binned, result = _move_after(
        tmp_path, monkeypatch, lambda root, binned: (binned / "V10").chmod(0))
    (root / "V10").chmod(0o755)

    assert not binned.exists()
    assert result.changed_paths == [str(root)]


@pytest.mark.parametrize("holds_something", [False, True])
def test_put_back_replaces_an_empty_new_folder_but_never_one_with_content(
        tmp_path, monkeypatch, holds_something):
    def deliver_and_recreate(root, binned):
        (binned / "V10" / "new.emlx").write_bytes(b"new mail")
        root.mkdir()
        if holds_something:
            (root / "fresh.db").write_bytes(b"made since")

    root, binned, result = _move_after(tmp_path, monkeypatch, deliver_and_recreate)

    assert binned.exists() is holds_something
    assert (root / "V10" / "new.emlx").exists() is not holds_something
    assert (root / "fresh.db").exists() is holds_something
    assert result.errors == int(holds_something)


def test_a_mail_folder_that_is_only_a_link_is_not_offered(tmp_path):
    root = _mail_with_a_future_dated_file(tmp_path)
    link = tmp_path / "link"
    link.symlink_to(root)
    with patch.object(mail, "MAIL_DIR", str(link)):
        result = mail.scan()

    assert result["items"] == []


def test_nothing_can_be_written_through_a_new_folder_the_put_back_replaced(tmp_path, monkeypatch):
    """Why put-back may replace an empty folder even while something holds it open."""
    held = []

    def deliver_recreate_and_hold(root, binned):
        (binned / "V10" / "new.emlx").write_bytes(b"new mail")
        root.mkdir()
        held.append(os.open(root, os.O_RDONLY))

    root, _, _ = _move_after(tmp_path, monkeypatch, deliver_recreate_and_hold)
    try:
        with pytest.raises(FileNotFoundError):
            os.open("late.emlx", os.O_CREAT | os.O_WRONLY, dir_fd=held[0])
    finally:
        os.close(held[0])
    assert (root / "V10" / "new.emlx").read_bytes() == b"new mail"
