import json
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

import storage_watch as sw
from scheduler import build_storage_plist

GB = 1_000_000_000
NOW = datetime(2026, 11, 5, 12, 0)
REAL_LOCAL_SNAPSHOTS = sw.local_snapshots


@pytest.fixture(autouse=True)
def _no_real_tmutil():
    with patch.object(sw, "local_snapshots", return_value=0):
        yield


@pytest.fixture(autouse=True)
def _no_real_trash(tmp_path):
    """check() empties old Trash: never the developer's."""
    with patch.object(sw, "trash_dirs", lambda unlisted=None: []), \
            patch.object(sw, "TRASH_STATE_PATH", tmp_path / "trash-state.json"):
        yield


@pytest.fixture
def bins(tmp_path, monkeypatch, binned_when_modified):
    """Two throwaway Trash folders, each with an entry binned 10 days ago and one binned now."""
    dirs = []
    for name in ("home-trash", "volume-trash"):
        d = tmp_path / name
        (d / "old-folder").mkdir(parents=True)
        (d / "old-folder" / "f").write_bytes(b"x" * 100)
        (d / "new").write_bytes(b"y")
        (d / "five-days").write_bytes(b"w")
        for path in (d / "old-folder" / "f", d / "old-folder"):
            os.utime(path, (time.time() - 10 * 86400,) * 2)
        os.utime(d / "five-days", (time.time() - 5 * 86400,) * 2)
        dirs.append(d)
    monkeypatch.setattr(sw, "trash_dirs", lambda unlisted=None: [str(d) for d in dirs])
    monkeypatch.setattr(sw.cleaner, "ERROR_LOG_PATH", tmp_path / "error.log")
    monkeypatch.setattr(sw.history, "HISTORY_PATH", str(tmp_path / "history.json"))
    return dirs


@pytest.fixture(autouse=True)
def _a_report_address():
    """The owner's own setting may be blank, which sends no email at all."""
    real = sw.cfg.get
    with patch.object(sw.cfg, "get",
                      side_effect=lambda k: "me@example.com" if k == "email_report_to" else real(k)):
        yield


def test_level_is_ok_at_or_above_the_warning_line():
    assert sw.level(30 * GB, 25, 10) == "ok"
    assert sw.level(25 * GB, 25, 10) == "ok"


def test_level_warns_below_25_gb():
    assert sw.level(24 * GB, 25, 10) == "warn"


def test_level_is_urgent_below_10_gb():
    assert sw.level(4.7 * GB, 25, 10) == "urgent"


def test_ok_never_alerts():
    assert not sw.should_alert("ok", {}, NOW, 24)


def test_first_warning_alerts():
    assert sw.should_alert("warn", {}, NOW, 24)


def test_same_level_within_realert_window_stays_quiet():
    state = {"level": "warn", "alerted_at": (NOW - timedelta(hours=3)).isoformat()}
    assert not sw.should_alert("warn", state, NOW, 24)


def test_same_level_after_realert_window_alerts_again():
    state = {"level": "warn", "alerted_at": (NOW - timedelta(hours=25)).isoformat()}
    assert sw.should_alert("warn", state, NOW, 24)


def test_escalation_to_urgent_alerts_at_once():
    state = {"level": "warn", "alerted_at": (NOW - timedelta(minutes=5)).isoformat()}
    assert sw.should_alert("urgent", state, NOW, 24)


def test_easing_from_urgent_to_warn_stays_quiet_inside_window():
    state = {"level": "urgent", "alerted_at": (NOW - timedelta(hours=1)).isoformat()}
    assert not sw.should_alert("warn", state, NOW, 24)


def test_unreadable_state_timestamp_alerts_rather_than_silences():
    assert sw.should_alert("warn", {"level": "warn", "alerted_at": "garbage"}, NOW, 24)


def test_top_users_puts_the_largest_first_trash_included(tmp_path):
    for name, size in (("Trash", 2_000), ("Downloads", 90_000), ("Caches", 300_000)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "blob").write_bytes(b"x" * size)
    (tmp_path / "Missing").mkdir()
    (tmp_path / "Missing").rmdir()
    users_cfg = [(n, tmp_path / n) for n in ("Trash", "Downloads", "Caches", "Missing")]
    with patch.object(sw, "SPACE_USERS", users_cfg):
        users = sw.top_users()
    assert [name for name, _ in users] == ["Caches", "Downloads", "Trash"]
    assert dict(users)["Caches"].bytes >= 300_000


@pytest.mark.parametrize("folder", [
    ".local/state/videoscribe", ".cache/uv", ".codex",
    "Library/Application Support/Google/Chrome", ".claude/projects",
])
def test_the_folders_that_filled_the_disk_are_measured(folder):
    assert sw.HOME / folder in [path for _, path in sw.SPACE_USERS]


def _todo(users):
    with patch.object(sw, "top_users", return_value=users), \
         patch.object(sw.emailer, "send_report", return_value=True) as send, \
         patch.object(sw, "notify"):
        sw._alert("warn", 20 * GB)
    return send.call_args.kwargs["action"]


def test_a_small_trash_is_not_what_the_email_asks_for():
    todo = _todo([("Codex", sw.Measure(18 * GB)), ("Downloads", sw.Measure(5 * GB)), ("Trash", sw.Measure(GB // 2))])
    assert "Codex" in todo and "18.0 GB" in todo
    assert "Trash" not in todo


def test_a_large_trash_is_offered_with_its_size_then_the_largest_folder():
    todo = _todo([("Trash", sw.Measure(72 * GB)), ("Codex", sw.Measure(18 * GB))])
    assert "Empty the Trash (72.0 GB) if nothing in it is still needed" in todo
    assert "Codex (18.0 GB)" in todo


def test_a_trash_that_could_not_be_measured_is_not_recommended():
    todo = _todo([("Codex", sw.Measure(18 * GB)), ("Trash", sw.Measure(None, complete=False, blocked=True))])
    assert "Trash" not in todo


def test_nothing_measured_names_no_folder():
    todo = _todo([("Codex", sw.Measure(None, complete=False, timed_out=True))])
    assert "could not measure any large folder" in todo
    assert "no measured folder reached 1 GB" not in todo
    assert "Codex" not in todo


def test_folders_read_in_full_and_empty_are_not_called_unmeasured():
    todo = _todo([("Codex", sw.Measure(0)), ("Downloads", sw.Measure(0))])
    assert "no measured folder reached 1 GB" in todo and "could not measure" not in todo


def test_a_partial_reading_too_small_to_state_is_not_called_the_largest():
    todo = _todo([("Codex", sw.Measure(GB // 20, complete=False, blocked=True))])
    assert "Codex" not in todo and "could not measure any large folder" in todo


def test_a_trash_bigger_than_the_named_folder_but_too_small_to_ask_about_is_allowed_for():
    todo = _todo([("Trash", sw.Measure(4 * GB)), ("Downloads", sw.Measure(GB))])
    assert todo == "Look through Downloads (1.0 GB), the largest folder measured apart from the Trash"


def test_a_folder_under_1_gb_is_not_named_as_where_the_space_went():
    todo = _todo([("Downloads", sw.Measure(40 * 1024 * 1024)), ("Desktop", sw.Measure(GB // 2))])
    assert "Downloads" not in todo and "Desktop" not in todo and "no measured folder reached 1 GB" in todo


def test_an_app_data_folder_is_not_offered_for_deleting_files_by_hand():
    todo = _todo([("Chrome (~/Library/Application Support/Google/Chrome)", sw.Measure(30 * GB)),
                  ("Downloads", sw.Measure(2 * GB))])
    assert "Look through" not in todo
    assert "Chrome" in todo and "inside that app" in todo


@pytest.mark.parametrize("name", ["Mail", "iPhone backups", "Xcode & simulators"])
def test_mail_backups_and_xcode_are_not_offered_for_deleting_files_by_hand(name):
    todo = _todo([(name, sw.Measure(30 * GB))])
    assert "Look through" not in todo
    assert name in todo and "inside that app" in todo


def test_a_lone_small_trash_does_not_claim_nothing_was_measured():
    todo = _todo([("Trash", sw.Measure(4 * GB))])
    assert "did not measure" not in todo and "apart from the Trash" in todo


def test_a_partly_read_folder_is_named_as_a_minimum():
    todo = _todo([("Codex", sw.Measure(9 * GB, complete=False))])
    assert "Codex (at least 9.0 GB" in todo


def _run_check(tmp_path, free, state=None):
    state_path = tmp_path / "state.json"
    if state is not None:
        state_path.write_text(json.dumps(state))
    sent, notes = [], []
    with patch.object(sw, "STATE_PATH", state_path), \
         patch.object(sw, "free_bytes", return_value=free), \
         patch.object(sw, "top_users", return_value=[("Trash", sw.Measure(72 * GB)), ("Downloads", sw.Measure(5 * GB))]), \
         patch.object(sw, "local_snapshots", return_value=0), \
         patch.object(sw.emailer, "send_report", side_effect=lambda *a, **k: sent.append((a, k)) or True), \
         patch.object(sw, "notify", side_effect=lambda t, m: notes.append((t, m))), \
         patch.object(sw.cfg, "get", side_effect=lambda k: {"storage_warn_gb": 25, "storage_urgent_gb": 10,
                                                             "storage_realert_hours": 24,
                                                             "email_report_to": "me@example.com"}.get(k)):
        lvl = sw.check(now=NOW)
    return lvl, sent, notes, state_path


def test_check_urgent_sends_urgent_email_and_notification_naming_the_trash(tmp_path):
    lvl, sent, notes, _ = _run_check(tmp_path, int(4.7 * GB))
    assert lvl == "urgent"
    assert len(sent) == 1 and len(notes) == 1
    (subject, body, to), kwargs = sent[0]
    assert to == "me@example.com"
    assert kwargs.get("urgent") and not kwargs.get("action")
    assert "4.7 GB" in subject
    assert body.index("Trash") < body.index("Downloads")
    assert "72.0 GB" in body


def test_check_warn_sends_action_email_not_urgent(tmp_path):
    _, sent, _, _ = _run_check(tmp_path, 20 * GB)
    assert sent[0][1].get("action") and not sent[0][1].get("urgent")


def test_check_records_alert_so_the_next_hour_is_quiet(tmp_path):
    _, sent1, _, state_path = _run_check(tmp_path, 20 * GB)
    saved = json.loads(state_path.read_text())
    _, sent2, notes2, _ = _run_check(tmp_path, 20 * GB, state=saved)
    assert len(sent1) == 1 and sent2 == [] and notes2 == []


def test_check_back_to_ok_clears_state_so_next_drop_alerts(tmp_path):
    state = {"level": "warn", "alerted_at": NOW.isoformat()}
    _, sent, _, state_path = _run_check(tmp_path, 60 * GB, state=state)
    assert sent == []
    assert json.loads(state_path.read_text()) == {"level": "ok"}


def test_check_ok_skips_measuring_space_users(tmp_path):
    with patch.object(sw, "top_users") as tu:
        state_path = tmp_path / "s.json"
        with patch.object(sw, "STATE_PATH", state_path), \
             patch.object(sw, "free_bytes", return_value=60 * GB):
            sw.check(now=NOW)
    tu.assert_not_called()


def test_failed_email_is_not_recorded_so_next_run_retries(tmp_path):
    state_path = tmp_path / "state.json"
    results = [False, True]
    sends = []

    def send(*a, **k):
        sends.append(a)
        return results[len(sends) - 1]

    with patch.object(sw, "STATE_PATH", state_path), \
         patch.object(sw, "free_bytes", return_value=20 * GB), \
         patch.object(sw, "top_users", return_value=[]), \
         patch.object(sw.emailer, "send_report", side_effect=send), \
         patch.object(sw, "notify"):
        sw.check(now=NOW)
        sw.check(now=NOW + timedelta(hours=1))
    assert len(sends) == 2
    assert json.loads(state_path.read_text())["level"] == "warn"


def test_state_file_that_is_not_an_object_is_treated_as_empty(tmp_path):
    lvl, sent, _, _ = _run_check(tmp_path, 20 * GB, state=[])
    assert lvl == "warn" and len(sent) == 1


def test_notification_goes_out_before_folders_are_measured():
    order = []
    with patch.object(sw, "notify", side_effect=lambda *a: order.append("notify")), \
         patch.object(sw, "top_users", side_effect=lambda: order.append("measure") or []), \
         patch.object(sw.emailer, "send_report", return_value=True):
        sw._alert("urgent", 4 * GB)
    assert order == ["notify", "measure"]


def test_alert_wording_does_not_tell_him_to_clear_a_folder():
    sent = []
    with patch.object(sw, "top_users", return_value=[("Documents", sw.Measure(40 * GB))]), \
         patch.object(sw.emailer, "send_report", side_effect=lambda *a, **k: sent.append((a, k)) or True), \
         patch.object(sw, "notify"):
        sw._alert("urgent", 4 * GB)
    (_, body, _), kwargs = sent[0]
    text = body + kwargs["urgent"]
    assert "loses nothing" not in text and "clear the largest" not in text.lower()
    assert "selected" in body.lower()


def test_bad_threshold_config_falls_back_to_defaults(tmp_path):
    state_path = tmp_path / "state.json"
    bad = {"storage_warn_gb": "lots", "storage_urgent_gb": -3, "storage_realert_hours": None}
    with patch.object(sw, "STATE_PATH", state_path), \
         patch.object(sw, "free_bytes", return_value=20 * GB), \
         patch.object(sw, "top_users", return_value=[]), \
         patch.object(sw.emailer, "send_report", return_value=True), \
         patch.object(sw, "notify"), \
         patch.object(sw.cfg, "get", side_effect=lambda k: bad.get(k, "x@example.com")):
        assert sw.check(now=NOW) == "warn"


def test_storage_plist_runs_hourly_check():
    plist = build_storage_plist()
    assert "<key>StartInterval</key>" in plist
    assert "<integer>3600</integer>" in plist
    assert "--storage-check" in plist
    assert "com.macmaid.storage" in plist


def test_main_storage_check_flag_runs_check():
    import main
    with patch.object(main.sys, "argv", ["main.py", "--storage-check"]), \
         patch("storage_watch.check", return_value="ok") as chk, \
         patch.object(main.reporter, "print_banner") as banner:
        main.main()
    chk.assert_called_once()
    banner.assert_not_called()


def test_unreadable_folder_is_reported_unknown_not_zero(tmp_path):
    locked = tmp_path / "locked"
    (locked / "inner").mkdir(parents=True)
    (locked / "inner" / "blob").write_bytes(b"x" * 50_000)
    (locked / "inner").chmod(0)
    try:
        measure = sw._measure(locked)
        assert not measure.complete
        assert sw._size_text(measure) == "could not be measured"
    finally:
        (locked / "inner").chmod(0o755)


def test_alert_body_says_when_a_folder_could_not_be_measured():
    sent = []
    with patch.object(sw, "top_users", return_value=[("Trash", sw.Measure(None, complete=False)), ("Caches", sw.Measure(4 * GB))]), \
         patch.object(sw.emailer, "send_report", side_effect=lambda *a, **k: sent.append(a) or True), \
         patch.object(sw, "notify"):
        sw._alert("warn", 20 * GB)
    body = sent[0][1]
    assert "Trash: could not be measured" in body
    assert "Trash: 0.0 GB" not in body


def _du(returncode, stdout, stderr=""):
    return patch.object(sw.subprocess, "run",
                        return_value=subprocess.CompletedProcess([], returncode, stdout, stderr))


def _body(users, snapshots=0):
    sent = []
    with patch.object(sw, "top_users", return_value=users), \
         patch.object(sw, "local_snapshots", return_value=snapshots), \
         patch.object(sw.emailer, "send_report", side_effect=lambda *a, **k: sent.append(a) or True), \
         patch.object(sw, "notify"):
        sw._alert("warn", 20 * GB)
    return sent[0][1]


def test_partly_readable_folder_reports_what_it_did_read_as_a_minimum(tmp_path):
    err = "du: /x/com.apple.HomeKit: Operation not permitted\n"
    with _du(1, "4048224\t/x\n", err):
        measure = sw._measure(tmp_path)
    assert measure == sw.Measure(4048224 * 1024, complete=False, blocked=True)
    assert sw._size_text(measure) == "at least 4.1 GB (part of it could not be read)"


def test_folder_macos_refuses_outright_says_it_was_blocked(tmp_path):
    with _du(1, "", "du: /x: Operation not permitted\n"):
        measure = sw._measure(tmp_path)
    assert measure.bytes is None and measure.blocked
    assert sw._size_text(measure) == "could not be measured (macOS blocked access)"


def test_folder_that_takes_too_long_says_so(tmp_path):
    with patch.object(sw.subprocess, "run", side_effect=subprocess.TimeoutExpired("du", 120)):
        measure = sw._measure(tmp_path)
    assert sw._size_text(measure) == "could not be measured (took too long)"


def test_partial_folder_is_ranked_by_its_minimum(tmp_path):
    sizes = {"a": sw.Measure(None, complete=False), "b": sw.Measure(2 * GB),
             "c": sw.Measure(9 * GB, complete=False)}
    for name in sizes:
        (tmp_path / name).mkdir()
    with patch.object(sw, "SPACE_USERS", [(n, tmp_path / n) for n in sizes]), \
         patch.object(sw, "_measure", side_effect=lambda p: sizes[p.name]):
        assert [name for name, _ in sw.top_users()] == ["c", "b", "a"]


def test_blocked_folder_adds_the_full_disk_access_explanation(tmp_path):
    with patch.object(sw.fda_launcher, "EXECUTABLE", tmp_path / "absent"):
        body = _body([("Mail", sw.Measure(None, complete=False, blocked=True, refused=True))])
    assert "Full Disk Access" in body and sw.sys.executable in body


def test_no_full_disk_access_note_when_nothing_was_blocked():
    assert "Full Disk Access" not in _body([("Mail", sw.Measure(GB))])


def test_alert_mentions_local_time_machine_snapshots():
    body = _body([], snapshots=2)
    assert "2 local Time Machine snapshot(s)" in body
    assert "may not free" in body


def test_alert_is_silent_about_snapshots_when_there_are_none():
    assert "snapshot(s) on this disk" not in _body([], snapshots=0)


def test_alert_says_when_snapshots_could_not_be_checked():
    assert "snapshots: could not be checked" in _body([], snapshots=None)


def test_local_snapshots_counts_only_snapshot_lines():
    out = ("Snapshots for disk /:\ncom.apple.TimeMachine.2026-11-25-135543.local\n"
           "com.apple.TimeMachine.2026-11-26-195912.local\n")
    with _du(0, out):
        assert REAL_LOCAL_SNAPSHOTS() == 2


def test_local_snapshots_is_unknown_when_tmutil_fails():
    with _du(1, "", "boom"):
        assert REAL_LOCAL_SNAPSHOTS() is None
    with patch.object(sw.subprocess, "run", side_effect=OSError):
        assert REAL_LOCAL_SNAPSHOTS() is None


def test_a_notification_macos_refuses_is_written_to_the_log(capsys):
    with _du(1, "", "17:18: syntax error"):
        sw.notify("title", "message")
    assert "notification failed: 17:18: syntax error" in capsys.readouterr().out


def test_a_refusal_that_is_not_valid_text_does_not_stop_the_alert(tmp_path, monkeypatch, capsys):
    fake = tmp_path / "osascript"
    fake.write_text("#!/bin/sh\nprintf '\\377 refused' >&2\nexit 1\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    sw.notify("title", "message")
    assert "refused" in capsys.readouterr().out



def test_a_blank_report_address_sends_no_email_and_counts_as_delivered(tmp_path):
    state_path = tmp_path / "state.json"
    notes = []
    with patch.object(sw, "STATE_PATH", state_path), \
         patch.object(sw, "free_bytes", return_value=20 * GB), \
         patch.object(sw, "top_users") as measured, \
         patch.object(sw.emailer, "send_report") as send, \
         patch.object(sw, "notify", side_effect=lambda t, m: notes.append(m) or True), \
         patch.object(sw.cfg, "get", side_effect=lambda k: "" if k == "email_report_to" else sw.cfg.DEFAULTS[k]):
        sw.check(now=NOW)
        sw.check(now=NOW + timedelta(hours=1))
    send.assert_not_called()
    measured.assert_not_called()
    assert len(notes) == 1 and "email" not in notes[0]
    assert json.loads(state_path.read_text())["level"] == "warn"


@pytest.mark.parametrize("users", [
    [("Caches", sw.Measure(4 * GB, complete=False, blocked=True))],
    [("Caches", sw.Measure(None, complete=False, blocked=True))],
    [("Mail", sw.Measure(3 * GB, complete=False, blocked=True))],
    [("Mail", sw.Measure(GB // 20, complete=False, blocked=True))],
])
def test_no_full_disk_access_note_for_a_partly_readable_folder(users):
    assert "Full Disk Access" not in _body(users)


@pytest.mark.parametrize("name", ["Trash", "Mail", "iPhone backups"])
def test_a_wholly_blocked_protected_folder_adds_the_note(name):
    assert "Full Disk Access" in _body([(name, sw.Measure(0, complete=False, blocked=True, refused=True))])


@pytest.mark.parametrize("mode, refused", [(0o000, True), (0o755, False)])
def test_only_a_folder_that_cannot_be_listed_counts_as_refused(tmp_path, mode, refused):
    folder = tmp_path / "folder"
    folder.mkdir()
    folder.chmod(mode)
    try:
        with _du(1, "0\t/x\n", "du: /x: Operation not permitted\n"):
            assert sw._measure(folder).refused is refused
    finally:
        folder.chmod(0o755)


def test_a_blank_address_alert_whose_banner_failed_is_retried(tmp_path):
    state_path = tmp_path / "state.json"
    with patch.object(sw, "STATE_PATH", state_path), \
         patch.object(sw, "free_bytes", return_value=20 * GB), \
         patch.object(sw, "_thin_snapshots_for_space", return_value=True), \
         patch.object(sw.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "no")) as run, \
         patch.object(sw.cfg, "get", side_effect=lambda k: "" if k == "email_report_to" else sw.cfg.DEFAULTS[k]):
        sw.check(now=NOW)
        sw.check(now=NOW + timedelta(hours=1))
    assert run.call_count == 2
    assert not state_path.exists()


def test_old_trash_is_emptied_and_recent_trash_kept(bins):
    result = sw.empty_old_trash(NOW)

    assert result.moved == 2 and result.errors == 0 and result.bytes_freed == 200
    for d in bins:
        assert sorted(os.listdir(d)) == ["five-days", "new"]
    [entry] = sw.history.load()
    assert entry["items_cleaned"] == 2
    assert json.loads(sw.TRASH_STATE_PATH.read_text()) == {"trash_emptied_on": "2026-11-05"}


def test_old_trash_is_emptied_once_a_day_from_two_in_the_morning(bins):
    assert sw.empty_old_trash(NOW.replace(hour=1, minute=59)) is None
    assert "old-folder" in os.listdir(bins[0])
    sw.empty_old_trash(NOW.replace(hour=2, minute=0))
    (bins[0] / "old-again").write_bytes(b"z")
    os.utime(bins[0] / "old-again", (time.time() - 10 * 86400,) * 2)

    assert sw.empty_old_trash(NOW + timedelta(hours=5)) is None
    assert (bins[0] / "old-again").exists()
    assert sw.empty_old_trash(NOW + timedelta(days=1)).moved == 1


def test_a_day_with_nothing_old_is_still_recorded(bins):
    for d in bins:
        shutil.rmtree(d / "old-folder")
    result = sw.empty_old_trash(NOW)

    assert result.moved == 0 and result.errors == 0
    [entry] = sw.history.load()
    assert entry["items_cleaned"] == 0


def test_a_trash_that_cannot_be_opened_removes_nothing_and_is_logged(bins, monkeypatch, tmp_path):
    locked = bins[0]
    real_listdir = os.listdir
    locked_inode = os.stat(locked).st_ino

    def listdir(p):
        if os.stat(p).st_ino == locked_inode:  # emptying lists by open handle, not path
            raise PermissionError(1, "Operation not permitted")
        return real_listdir(p)

    monkeypatch.setattr(sw.cleaner.os, "listdir", listdir)

    result = sw.empty_old_trash(NOW)

    assert result.moved == 1 and result.errors == 1  # only the other Trash was emptied
    assert "old-folder" in real_listdir(locked)
    assert f"{locked}\t" in (tmp_path / "error.log").read_text()


def test_a_trash_that_cannot_be_examined_is_logged_not_skipped(bins, monkeypatch, tmp_path):
    real_stat = os.stat
    monkeypatch.setattr(sw.os, "stat", lambda p, *a, **k: (_ for _ in ()).throw(
        PermissionError(1, "Operation not permitted")) if p == str(bins[1]) else real_stat(p, *a, **k))

    result = sw.empty_old_trash(NOW)

    assert result.errors == 1 and "old-folder" in os.listdir(bins[1])
    assert f"{bins[1]}\t" in (tmp_path / "error.log").read_text()


def test_a_trash_on_a_volume_with_none_yet_is_not_an_error(bins, monkeypatch, tmp_path):
    monkeypatch.setattr(sw, "trash_dirs", lambda unlisted=None: [str(tmp_path / "absent")])

    assert sw.empty_old_trash(NOW).errors == 0


def test_a_volume_list_that_fails_is_logged(bins, monkeypatch, tmp_path):
    def dirs(unlisted=None):
        unlisted.append("/Volumes")
        return []
    monkeypatch.setattr(sw, "trash_dirs", dirs)

    assert sw.empty_old_trash(NOW).errors == 1
    assert "/Volumes\tcould not be listed" in (tmp_path / "error.log").read_text()


def _retention(value):
    real = sw.cfg.get
    return patch.object(sw.cfg, "get", side_effect=lambda k: value if k == "trash_retention_days" else real(k))


def test_a_shorter_retention_setting_is_used(bins):
    with _retention(3):
        assert sw.empty_old_trash(NOW).moved == 4
    for d in bins:
        assert sorted(os.listdir(d)) == ["new"]


@pytest.mark.parametrize("bad", [0, -3, 0.5, 3.0, float("inf"), float("nan"), True, "3", None])
def test_unusable_retention_falls_back_to_seven_days(bins, bad):
    with _retention(bad):
        sw.empty_old_trash(NOW)
    for d in bins:
        assert sorted(os.listdir(d)) == ["five-days", "new"]


def test_unsaveable_state_empties_nothing(bins, monkeypatch, tmp_path):
    monkeypatch.setattr(sw, "TRASH_STATE_PATH", tmp_path / "missing" / "state.json")

    assert sw.empty_old_trash(NOW) is None
    assert "old-folder" in os.listdir(bins[0])


def test_check_empties_old_trash_before_reading_free_space(bins):
    order = []
    with patch.object(sw, "empty_old_trash", side_effect=lambda now: order.append("empty")), \
            patch.object(sw, "free_bytes", side_effect=lambda: order.append("free") or 100 * GB):
        sw.check(NOW)
    assert order == ["empty", "free"]


def test_alert_says_old_trash_is_emptied_daily(tmp_path):
    with patch.object(sw, "STATE_PATH", tmp_path / "s.json"), \
            patch.object(sw, "free_bytes", return_value=20 * GB), \
            patch.object(sw, "top_users", return_value=[("Trash", sw.Measure(12 * GB))]), \
            patch.object(sw, "notify", return_value=True), \
            patch.object(sw.emailer, "send_report", return_value=True) as send:
        sw.check(NOW)
    body = send.call_args.args[1]
    assert "binned more than 7 days ago once a day" in body
    assert "MacMaid only empties what has been there over 7 days" in send.call_args.kwargs["action"]


def _low_space_check(bins, tmp_path, free_values):
    """check() with free space read from `free_values`, each trash removal moving it to the next value."""
    sent = []
    deleted = []
    real = sw.cleaner._delete_checked

    def counting(name, *a, **k):
        ok = real(name, *a, **k)
        if ok:
            deleted.append(name)
        return ok

    def free():
        return free_values[min(len(deleted), len(free_values) - 1)] if len(free_values) > 1 else free_values[0]

    with patch.object(sw, "STATE_PATH", tmp_path / "state.json"), \
            patch.object(sw.cleaner, "added_time", lambda p, dir_fd=None: os.stat(p, dir_fd=dir_fd, follow_symlinks=False).st_mtime), \
            patch.object(sw.cleaner, "_delete_checked", counting), \
            patch.object(sw, "free_bytes", free), \
            patch.object(sw, "top_users", return_value=[]), \
            patch.object(sw, "notify", return_value=True), \
            patch.object(sw.emailer, "send_report", side_effect=lambda *a, **k: sent.append((a, k)) or True):
        level = sw.check(NOW.replace(hour=1))
    return level, sent, deleted


def test_low_space_empties_two_day_old_trash_oldest_first_and_stops_when_enough(bins, tmp_path):
    # home-trash holds old-folder (10 days) and five-days (5 days); enough after the first removal
    level, sent, deleted = _low_space_check(bins, tmp_path, [20 * GB, 30 * GB])
    assert deleted == ["old-folder"]
    assert sorted(os.listdir(bins[0])) == ["five-days", "new"]
    assert (bins[1] / "old-folder").exists()
    assert level == "ok" and sent == []


def test_low_space_still_low_after_emptying_emails_with_what_was_freed(bins, tmp_path):
    level, sent, deleted = _low_space_check(bins, tmp_path, [20 * GB])
    assert deleted == ["old-folder", "five-days", "old-folder", "five-days"]
    assert level == "warn" and len(sent) == 1
    assert "this run removed 4 item(s), 0.0 GB" in sent[0][0][1]
    for d in bins:
        assert "new" in os.listdir(d)


def test_enough_space_keeps_the_seven_day_rule(bins, tmp_path):
    level, sent, deleted = _low_space_check(bins, tmp_path, [60 * GB])
    assert level == "ok" and deleted == []
    assert "five-days" in os.listdir(bins[0])


def test_low_space_leaves_another_volumes_trash_to_the_seven_day_rule(bins, tmp_path):
    real_stat = os.stat
    other = str(bins[1])

    def stat(path, *a, **k):
        info = real_stat(path, *a, **k)
        if str(path) == other:
            return os.stat_result((*info[:2], info.st_dev + 1, *info[3:]))
        return info

    with patch.object(sw.os, "stat", stat):
        level, sent, deleted = _low_space_check(bins, tmp_path, [20 * GB])
    assert (bins[1] / "old-folder").exists() and (bins[1] / "five-days").exists()
    assert not (bins[0] / "five-days").exists()


@pytest.mark.parametrize("warn", [float("inf"), 1e9])
def test_an_absurd_warning_line_never_purges_the_trash(bins, warn):
    result = sw._empty_trash_for_space(warn)
    assert result.moved == 0 and (bins[0] / "five-days").exists()


@pytest.fixture
def tmutil(tmp_path, monkeypatch):
    """A stand-in tmutil that records how it was called."""
    calls = tmp_path / "tmutil-calls"
    stub = tmp_path / "tmutil"
    stub.write_text(f'#!/bin/sh\necho "$@" >> "{calls}"\n')
    stub.chmod(0o755)
    monkeypatch.setattr(sw, "TMUTIL", str(stub), raising=False)
    return lambda: calls.read_text().splitlines() if calls.exists() else []


def test_low_space_thins_snapshots_before_emptying_trash(bins, tmp_path, tmutil):
    seen = []

    def empty(warn_gb):
        seen.append(tmutil())
        return sw.cleaner.CleanResult()

    with patch.object(sw, "_empty_trash_for_space", empty):
        _low_space_check(bins, tmp_path, [20 * GB])
    assert seen == [[f"thinlocalsnapshots / {5 * GB} 1"]]


def test_thinning_that_frees_enough_keeps_the_trash_and_sends_nothing(bins, tmp_path, tmutil):
    def free():
        return 60 * GB if tmutil() else 16 * GB

    with patch.object(sw, "STATE_PATH", tmp_path / "state.json"), \
            patch.object(sw, "free_bytes", free), \
            patch.object(sw, "notify") as banner, \
            patch.object(sw.emailer, "send_report") as send:
        assert sw.check(NOW.replace(hour=1)) == "ok"
    assert "five-days" in os.listdir(bins[0]) and "old-folder" in os.listdir(bins[0])
    send.assert_not_called()
    banner.assert_not_called()


def test_enough_space_never_thins_snapshots(bins, tmp_path, tmutil):
    _low_space_check(bins, tmp_path, [60 * GB])
    assert tmutil() == []


@pytest.mark.parametrize("warn", [float("inf"), 1e9])
def test_an_absurd_warning_line_never_thins_snapshots(tmutil, warn):
    sw._thin_snapshots_for_space(warn)
    assert tmutil() == []


@pytest.mark.parametrize("script", ["#!/bin/sh\necho nope >&2\nexit 1\n", "#!/bin/sh\nexec sleep 5\n", None])
def test_thinning_that_fails_is_logged_and_the_trash_and_alert_still_happen(tmp_path, monkeypatch, capsys, script):
    stub = tmp_path / "broken-tmutil"
    if script:
        stub.write_text(script)
        stub.chmod(0o755)
    monkeypatch.setattr(sw, "TMUTIL", str(stub))
    monkeypatch.setattr(sw, "THIN_TIMEOUT_SECONDS", 0.5)
    with patch.object(sw, "STATE_PATH", tmp_path / "state.json"), \
            patch.object(sw, "free_bytes", return_value=20 * GB), \
            patch.object(sw, "top_users", return_value=[]), \
            patch.object(sw, "notify", return_value=True), \
            patch.object(sw, "_empty_trash_for_space", return_value=sw.cleaner.CleanResult()) as empty, \
            patch.object(sw.emailer, "send_report", return_value=True) as send:
        assert sw.check(NOW) == "warn"
    empty.assert_called_once()
    assert "could not thin the local Time Machine snapshots" in send.call_args.args[1]
    assert "snapshot thinning failed" in capsys.readouterr().out


def test_alert_says_snapshots_are_thinned_before_the_trash_is_touched(tmp_path, tmutil):
    _, sent, _, _ = _run_check(tmp_path, 20 * GB)
    body = sent[0][0][1]
    assert "first asks macOS to thin local Time Machine snapshots, then empties Trash entries" in body
    assert "could not thin" not in body


def test_space_freed_since_the_first_reading_never_thins_snapshots(tmutil):
    with patch.object(sw, "free_bytes", return_value=30 * GB):
        assert sw._thin_snapshots_for_space(25)
    assert tmutil() == []


def test_thinning_asks_only_for_what_is_short_at_the_time(tmutil):
    with patch.object(sw, "free_bytes", return_value=23 * GB):
        sw._thin_snapshots_for_space(25)
    assert [call.split()[2] for call in tmutil()] == [str(2 * GB)]


@pytest.mark.parametrize(("free", "urgency"), [(24 * GB, "1"), (10 * GB, "1"), (9 * GB, "4")])
def test_only_urgent_space_thins_at_the_urgency_that_can_stop_a_backup(tmutil, free, urgency):
    with patch.object(sw, "free_bytes", return_value=free):
        sw._thin_snapshots_for_space(25)
    assert [call.split()[3] for call in tmutil()] == [urgency]


def test_folders_are_measured_at_the_same_time_so_timeouts_do_not_add_up(tmp_path):
    together = threading.Barrier(len(sw.SPACE_USERS), timeout=5)

    def du(command, **kwargs):
        together.wait()
        return subprocess.CompletedProcess(command, 0, stdout="4\tx\n", stderr="")

    users_cfg = [(name, tmp_path) for name, _ in sw.SPACE_USERS]
    with patch.object(sw, "SPACE_USERS", users_cfg), patch.object(sw.subprocess, "run", du):
        users = sw.top_users()
    assert [measure.bytes for _, measure in users] == [4096] * len(users_cfg)


@pytest.mark.parametrize("free", [25 * GB, 27 * GB])
def test_an_urgent_line_above_the_warning_line_never_thins_with_nothing_short(tmutil, free):
    real = sw._setting
    with patch.object(sw, "free_bytes", return_value=free), \
            patch.object(sw, "_setting", side_effect=lambda k: 30 if k == "storage_urgent_gb" else real(k)):
        assert sw._thin_snapshots_for_space(25)
    assert tmutil() == []


def test_an_urgent_line_above_the_warning_line_thins_at_warning_urgency(tmutil):
    real = sw._setting
    with patch.object(sw, "free_bytes", return_value=24 * GB), \
            patch.object(sw, "_setting", side_effect=lambda k: 30 if k == "storage_urgent_gb" else real(k)):
        sw._thin_snapshots_for_space(25)
    assert [call.split()[3] for call in tmutil()] == ["1"]


@pytest.fixture
def big_trash(tmp_path, monkeypatch):
    """A Trash holding a 18 GB entry binned 1 day ago, a 2 GB one binned 1.5 days ago and a 1 KB one."""
    trash = tmp_path / "trash"
    trash.mkdir()
    binned = {}
    for name, size, days in (("side-copies", 18 * GB, 1), ("old-video", 2 * GB, 1.5), ("note", 1000, 1)):
        path = trash / name
        with open(path, "wb") as f:
            f.truncate(size)
        binned[name] = NOW.timestamp() - days * 86400
        os.utime(path, (binned[name],) * 2)
    monkeypatch.setattr(sw, "trash_dirs", lambda unlisted=None: [str(trash)])
    monkeypatch.setattr(sw.cleaner, "added_time", lambda p, dir_fd=None: binned[p])
    monkeypatch.setattr(sw, "HOME", tmp_path)
    monkeypatch.setattr(sw.cleaner, "_file_bytes", lambda info, allocated: info.st_size)  # sparse files stand in for big ones
    monkeypatch.setattr(sw.cleaner, "private_size", lambda p, dir_fd=None: os.stat(p, dir_fd=dir_fd).st_size)  # no clones
    return trash


def _trash_email(free, snapshots=0, level="warn", **extra):
    sent = []
    with patch.object(sw, "top_users", return_value=[]), \
            patch.object(sw, "local_snapshots", return_value=snapshots), \
            patch.object(sw, "free_bytes", return_value=free), \
            patch.object(sw, "notify", return_value=True), \
            patch.object(sw.emailer, "send_report", side_effect=lambda *a, **k: sent.append((a, k)) or True):
        sw._alert(level, free, **{"now": NOW, **extra})
    (_, body, _), kwargs = sent[0]
    return body, kwargs


def test_alert_names_big_trash_entries_and_when_the_two_day_rule_takes_them(big_trash):
    body, _ = _trash_email(10 * GB, snapshots=2)
    assert "side-copies: 18.0 GB, goes at 12:00 on 06 Nov" in body
    assert "old-video: 2.0 GB, goes at 00:00 on 06 Nov" in body
    assert "note" not in body.split("Trash entries of")[1].split("MacMaid empties")[0]


def test_alert_says_nothing_needs_doing_when_what_goes_within_a_day_lifts_free_space(big_trash):
    body, kwargs = _trash_email(10 * GB)
    assert "brings free space back over 25.0 GB, so nothing needs doing" in body
    assert "action" not in kwargs and "urgent" not in kwargs


def test_alert_still_asks_when_a_snapshot_may_hold_the_space(big_trash):
    body, kwargs = _trash_email(10 * GB, snapshots=1)
    assert "nothing needs doing" not in body
    assert "may not show up while the local snapshots below exist" in body
    assert kwargs.get("action")


def test_alert_still_asks_when_the_entries_going_soon_are_too_small(big_trash):
    body, kwargs = _trash_email(2 * GB)
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_an_urgent_alert_always_asks_even_when_the_trash_will_cover_it(big_trash):
    _, kwargs = _trash_email(4 * GB, level="urgent")
    assert kwargs.get("urgent") and "action" not in kwargs


def test_an_entry_with_no_binned_time_is_said_to_stay(big_trash, monkeypatch):
    monkeypatch.setattr(sw.cleaner, "added_time", lambda p, dir_fd=None: None)
    body, kwargs = _trash_email(10 * GB)
    assert "side-copies: 18.0 GB, MacMaid cannot tell when it was binned, so it will not remove it" in body
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_an_unreadable_trash_entry_is_said_to_be_missing_from_the_list(big_trash, monkeypatch):
    real = sw.cleaner._entry_size

    def size(name, fd, **kwargs):
        if name == "old-video":
            raise PermissionError("no")
        return real(name, fd, **kwargs)

    monkeypatch.setattr(sw.cleaner, "_entry_size", size)
    body, kwargs = _trash_email(10 * GB)
    assert "the list may be missing entries" in body
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_trash_entries_lists_largest_first_with_the_time_binned(big_trash):
    found, complete = sw.cleaner.trash_entries(str(big_trash), GB)
    assert complete
    assert [(e.name, e.size) for e in found] == [("side-copies", 18 * GB), ("old-video", 2 * GB)]
    assert found[0].binned_at == pytest.approx(NOW.timestamp() - 86400)


def test_trash_entries_stops_at_its_deadline_and_says_so(big_trash):
    found, complete = sw.cleaner.trash_entries(str(big_trash), GB, deadline=time.monotonic() - 1)
    assert found == [] and not complete


def test_a_failed_cleanup_never_says_nothing_needs_doing(big_trash):
    cleaned = sw.cleaner.CleanResult(errors=1)
    body, kwargs = _trash_email(10 * GB, cleaned=cleaned)
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_an_entry_already_due_but_still_there_blocks_the_all_clear(big_trash, monkeypatch):
    old = NOW.timestamp() - 3 * 86400
    monkeypatch.setattr(sw.cleaner, "added_time", lambda p, dir_fd=None: old if p == "old-video" else NOW.timestamp() - 86400)
    os.utime(big_trash / "old-video", (old, old))
    body, kwargs = _trash_email(10 * GB)
    assert "old-video: 2.0 GB, old enough to go at the next check while space is low" in body
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_free_space_read_again_after_the_scans_decides_the_all_clear(big_trash):
    sent = []
    with patch.object(sw, "top_users", return_value=[]), patch.object(sw, "local_snapshots", return_value=0), \
            patch.object(sw, "free_bytes", return_value=1 * GB), patch.object(sw, "notify", return_value=True), \
            patch.object(sw.emailer, "send_report", side_effect=lambda *a, **k: sent.append(k) or True):
        sw._alert("warn", 10 * GB, now=NOW)
    assert sent[0].get("action")


def test_a_sparse_file_counts_for_what_it_occupies_not_what_it_claims(tmp_path):
    trash = tmp_path / "t"
    trash.mkdir()
    with open(trash / "sparse", "wb") as f:
        f.truncate(5 * GB)
    found, complete = sw.cleaner.trash_entries(str(trash), GB)
    assert found == [] and complete


def test_one_slow_entry_cannot_outlast_the_deadline(tmp_path):
    trash = tmp_path / "t"
    (trash / "deep").mkdir(parents=True)
    (trash / "deep" / "f").write_bytes(b"x")
    found, complete = sw.cleaner.trash_entries(str(trash), 0, deadline=time.monotonic() - 1)
    assert found == [] and not complete


def test_a_cloned_entry_does_not_count_towards_the_all_clear(big_trash, monkeypatch):
    monkeypatch.setattr(sw.cleaner, "private_size", lambda p, dir_fd=None: 0 if p == "side-copies" else os.stat(p, dir_fd=dir_fd).st_size)
    body, kwargs = _trash_email(10 * GB)
    assert "side-copies: 18.0 GB, goes at" in body
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_an_entry_whose_exclusive_size_cannot_be_read_does_not_count_towards_the_all_clear(big_trash, monkeypatch):
    monkeypatch.setattr(sw.cleaner, "private_size", lambda p, dir_fd=None: None)
    body, kwargs = _trash_email(10 * GB)
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_private_size_reads_zero_for_an_apfs_clone(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(os.urandom(2_000_000))
    if subprocess.run(["cp", "-c", str(a), str(b)], capture_output=True).returncode:
        pytest.skip("not an APFS volume")
    from modules.base import private_size
    assert private_size(str(a)) == 0 == private_size(str(b))
    c = tmp_path / "c"
    c.write_bytes(os.urandom(2_000_000))
    assert private_size(str(c)) >= 2_000_000


def test_a_flat_folder_of_many_files_is_stopped_by_the_deadline(tmp_path, monkeypatch):
    trash = tmp_path / "t"
    (trash / "flat").mkdir(parents=True)
    for i in range(50):
        (trash / "flat" / f"f{i}").write_bytes(b"x")
    clock = iter(range(1000))
    monkeypatch.setattr(sw.cleaner.time, "monotonic", lambda: next(clock))
    found, complete = sw.cleaner.trash_entries(str(trash), 0, deadline=5)
    assert found == [] and not complete


def test_the_age_walk_of_a_folder_is_stopped_by_the_deadline(tmp_path):
    from modules.base import newest_mtime
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f").write_bytes(b"x")
    with pytest.raises(TimeoutError):
        newest_mtime(str(tmp_path / "d"), strict=True, deadline=time.monotonic() - 1)


def test_the_two_day_rule_is_counted_in_elapsed_seconds_across_a_clock_change(big_trash, monkeypatch):
    os.environ["TZ"] = "Europe/London"
    time.tzset()
    try:
        binned = datetime(2027, 3, 27, 12, 0).timestamp()  # Saturday noon, the day before spring DST
        monkeypatch.setattr(sw.cleaner, "added_time", lambda p, dir_fd=None: binned)
        for n in ("side-copies", "old-video"):
            os.utime(big_trash / n, (binned, binned))
        body, _ = _trash_email(10 * GB, now=datetime(2027, 3, 29, 12, 30))
        assert "goes at 13:00" in body
        body, _ = _trash_email(10 * GB, now=datetime(2027, 3, 29, 13, 30))
        assert "old enough to go at the next check" in body
    finally:
        os.environ.pop("TZ", None)
        time.tzset()


def test_data_written_while_an_entry_is_sized_is_seen_by_its_age(big_trash, monkeypatch):
    real = sw.cleaner._exclusive_bytes

    def measured_then_written(name, fd, deadline=None):
        size = real(name, fd, deadline)
        if name == "side-copies":
            os.utime(big_trash / name, (NOW.timestamp(), NOW.timestamp()))
        return size

    monkeypatch.setattr(sw.cleaner, "_exclusive_bytes", measured_then_written)
    body, kwargs = _trash_email(10 * GB)
    assert "nothing needs doing" not in body and kwargs.get("action")


def test_a_nested_rewrite_behind_the_age_walk_marks_the_list_incomplete(tmp_path, monkeypatch):
    trash = tmp_path / "t"
    (trash / "e" / "sub").mkdir(parents=True)
    (trash / "e" / "sub" / "f").write_bytes(b"x")
    real = sw.cleaner.newest_mtime
    later = time.time() + 3600

    def walked_then_rewritten(*args, **kwargs):
        newest = real(*args, **kwargs)
        os.utime(trash / "e" / "sub" / "f", (later, later))
        return newest

    monkeypatch.setattr(sw.cleaner, "newest_mtime", walked_then_rewritten)
    found, complete = sw.cleaner.trash_entries(str(trash), 0)
    assert not complete
    assert found[0].binned_at == pytest.approx(later)


def test_exclusive_bytes_sums_private_files_and_counts_hard_links_and_clones_as_nothing(tmp_path, monkeypatch):
    folder = tmp_path / "e"
    folder.mkdir()
    (folder / "own").write_bytes(b"x" * 100)
    (folder / "clone").write_bytes(b"x" * 100)
    (folder / "linked").write_bytes(b"x" * 100)
    os.link(folder / "linked", folder / "linked2")
    monkeypatch.setattr(sw.cleaner, "private_size", lambda p, dir_fd=None: 0 if p == "clone" else 100)
    fd = os.open(tmp_path, os.O_RDONLY)
    try:
        assert sw.cleaner._exclusive_bytes("e", fd) == 100
        monkeypatch.setattr(sw.cleaner, "private_size", lambda p, dir_fd=None: None if p == "own" else 100)
        assert sw.cleaner._exclusive_bytes("e", fd) is None
        with pytest.raises(TimeoutError):
            sw.cleaner._exclusive_bytes("e", fd, deadline=time.monotonic() - 1)
    finally:
        os.close(fd)


def test_a_tree_of_empty_folders_is_stopped_by_the_deadline(tmp_path):
    for i in range(5):
        (tmp_path / "e" / f"d{i}").mkdir(parents=True)
    fd = os.open(tmp_path, os.O_RDONLY)
    try:
        for fn in (sw.cleaner._entry_size, sw.cleaner._exclusive_bytes):
            with pytest.raises(TimeoutError):
                fn("e", fd, deadline=time.monotonic() - 1)
    finally:
        os.close(fd)
