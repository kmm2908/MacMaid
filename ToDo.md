<!-- GENERATED FROM TRELLO — do not edit. Board 6a8724fa3e644cd94e6f0a61 · fetched 2026-12-30T20:11Z
     Cards: 78 · renderer v1 · Regenerate: trello sync MacMaid -->

# MacMaid — backlog

The board is authoritative: https://trello.com/b/aFzZdqPQ/macmaid

Edits here are discarded on the next `trello sync`. To change something, move the
card, or run `trello work MacMaid <ref>` / `trello done MacMaid <ref>` —
the ref is the code after `card:` at the end of its line.

## Backlog

- [ ] Watch system log for apps force-quit to free disk space `⏸ ON HOLD` <!-- card:svHiPtA7 -->
      Deliberately not built with XdqURsS7 (2026-11-05). Build only if an app is force-quit while ~/Library/Logs/mac-maid-storage-state.json says ok. Measured: 39 CacheDeleteAppContainerCaches events in the last 2 days, RoboForm the main victim, the latest at 18:19 on 2026-11-05 alongside an urgency-3 purge on /System/Volumes/Data, i.e. the disk was genuinely low then, which the hourly free-space check now catches. Cost: a 1-hour 'log show' query takes ~21s CPU, so running it hourly is not free. Gotcha: in zsh call /usr/bin/log, the bare 'log' is a shell builtin.
## Next

- [ ] Stop the nightly cleanup deleting backup job logs <!-- card:rQtLSNAm -->
      Seen 30 Dec from General (card ef0irKmX): the nightly 'Remove log files older than 7 days' removed ~/Library/Logs/storage-drive-copy.log (19 MB) and emptied ~/Library/Logs/photos-archive/. Weekly jobs lose their history, so nobody can tell whether they ran. Fix: keep logs of com.fred backup jobs, or a longer age for them (modules/logs.py).
## Done

- [x] Open the MacMaid project tab and type "find what is using up the main disk right <!-- card:C4Ff2xHL -->
      - Next: Open the MacMaid project tab and type "find what is using up the main disk right now, without deleting anything" (I recommend this over another restart or deleting files, because the space has been swinging widely since today's restart and the cause is not known).
      - Why: The main disk is low again: it showed about 25 GB free at the start of this check and about 15 GB a few minutes later, against a 25 GB warning line; I could only look, so I changed nothing and did not find what is using the space.
      - From ticket /t b776; its email is in the inbox under * NEEDS YOU
- [x] When your running Claude tabs have finished their work, click the Apple menu at <!-- card:gXC8MPwU -->
      - Next: When your running Claude tabs have finished their work, click the Apple menu at the top left of the screen and click Restart; I recommend this because it should free roughly 8 GB of temporary memory files without deleting any of your files.
      - Why: The main disk is still tight, moving between about 23.6 and 25 GB free around the 25 GB warning line, mostly because temporary memory files have grown to about 9 GB and a restart should clear them; I changed and deleted nothing.
      - From ticket /t b776; its email is in the inbox under * NEEDS YOU
- [x] Restart the Mac when convenient (save your work, click the Apple menu at the top <!-- card:IbxvFSTT -->
      - Next: Restart the Mac when convenient (save your work, click the Apple menu at the top left, then Restart); I recommend this over deleting anything, because it should free about 10 GB and removes none of your files.
      - Why: The main disk is still slightly under MacMaid's 25 GB warning line (about 24.7 GB free, well clear of the 10 GB danger point), and about 10 GB is being used as overflow memory that a restart should give back; I deleted and changed nothing.
      - From ticket /t 2e0a; its email is in the inbox under * NEEDS YOU
- [x] STATUS.md contradicts the repo after today's commits <!-- card:DrfvGVlh -->
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      - “_Last updated: 2026-12-23_” — [STATUS.md itself](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/STATUS.md:2) records an accepted residual dated 2026-12-25 later in the file.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:rDGKwWNm -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-24.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      [cleaner.py:322](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/cleaner.py:322) — With 10 GB free and a 16 GB nested Trash file due within 24 hours, a hard link created after the second scan visits the file leaves both measurements at 16 GB and mtimes unchanged. MacMaid says nothing needs doing, but deletion later frees 0. Fix: never suppress the action email using non-atomic predicted savings; add a regression test linking after the second sample.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:Cmacypqj -->
      `*****************************`
      STATUS is mostly accurate, with one should-fix omission.
      \## Critical
      None.
      \## Should-fix
      > “when what goes within 24 hours lifts free space back over the warning line … a warning-level email says nothing needs doing”
      [cleaner.py](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/cleaner.py:290) now marks the Trash list incomplete when an entry changes during measurement; [storage_watch.py](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/storage_watch.py:328) then withholds that all-clear. STATUS omits this new condition.
      - Next: close this tab — everything here is finished.
- [x] 1 module(s) changed today with no test touching them <!-- card:nAZjB1N9 -->
      Changed today, and no test changed today imports or patches them:
      - cleaner.py
      a module counts as tested only if a test changed the same day imports it, names its path in a subprocess, is paired by name and directory with a test file (x_selftest.py beside x.py), or it declares a --selftest mode; this reports what nothing exercised today, not coverage
- [x] Codex review of today's commits — findings <!-- card:OumWLai8 -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-23.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      One should-fix race remains.
      \## Critical
      None.
      \## Should-fix
      - `cleaner.py:322` — With 10 GB free and an 18 GB Trash file due within 24 hours, creating a same-volume hard link after `_exclusive_bytes()` leaves mtimes unchanged. MacMaid counts 18 GB as reclaimable although deletion frees nothing, then reports “nothing needs doing.” Fix: compare handle-relative tree fingerprints—including inode, ctime, size, and link count—before and after measuring; mark changed entries incomplete.
      - Next: run `$source-command-go` — this finding needs a code fix.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:3veCvF0t -->
      `*****************************`
      One should-fix finding; no critical findings.
      \## Critical
      None.
      \## Should-fix
      “**Test suite**: 701 tests, all passing, 0 skipped (full run 2026-12-21, card XE1itpiP)” is stale. [tests/test_cleaner.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/tests/test_cleaner.py:156>) added two tests afterward, making 703.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:Va6FvfJJ -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-22.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      [cleaner.py:318](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/cleaner.py:318) — With 10 GB free, a 25 GB threshold, and a 47-hour-old 18 GB Trash folder, replacing its cloned content with 18 GB of private data after the age read makes MacMaid suppress the action email, although cleanup retains the new data for two days. Fix by measuring exclusive bytes before the final age read, verifying identity/mtime across both reads, and marking changed entries incomplete.
      Verification: AST and secret scans passed; pytest could not start because the read-only sandbox provides no writable temporary directory.
      - Next: close this tab — everything here is finished.
- [x] 1 module(s) changed today with no test touching them <!-- card:1C8j94ew -->
      Changed today, and no test changed today imports or patches them:
      - cleaner.py
      a module counts as tested only if a test changed the same day imports it, names its path in a subprocess, is paired by name and directory with a test file (x_selftest.py beside x.py), or it declares a --selftest mode; this reports what nothing exercised today, not coverage
- [x] Codex review of today's commits — findings <!-- card:XE1itpiP -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-21.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      Three should-fix defects found.
      \## Critical
      None.
      \## Should-fix
      - `cleaner.py:109`, `storage_watch.py:332` — At 10 GB free, an 18 GB APFS clone or hard-linked file can trigger the 25 GB all-clear although deletion frees nothing. Retain the action unless exclusive allocation is provable.
      - `cleaner.py:104`, `cleaner.py:256` — Millions of files in one flat folder exceed the 60-second budget because the file loop and second age walk are unbounded. Use one streaming, deadline-aware walk.
      - `storage_watch.py:320` — Across spring DST, Saturday noon counts as due Monday noon, but the cleaner’s 172800-second cutoff is 13:00. Calculate in epoch seconds, then format.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:pz0Ma7LT -->
      `*****************************`
      Two findings: one Critical and one Should-fix.
      \## Critical
      > “Below 25 GB free … emails (`--action`)”
      `storage_watch.py` contradicts this: qualifying warning emails deliberately omit `--action`.
      \## Should-fix
      > `_Last updated: 2026-12-19_`
      `STATUS.md` itself contains changes dated 2026-12-20.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:fV96MGgu -->
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      “**Test suite**: 674 tests, all passing, 0 skipped” is stale. [tests/test_storage_watch.py](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/tests/test_storage_watch.py:183) adds four test cases, making 678. No other contradictions found.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:MSOE1wNr -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-20.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      - `storage_watch.py:262` — With `[("Codex", Measure(None, complete=False, timed_out=True))]`, the alert claims no measured folder reached 1 GB although nothing was measured. Fix: preserve the measurement-failure message when `measured` is empty; use the new wording only when usable measurements exist.
      - Next: close this tab — everything here is finished.
- [x] Low-space email: name what is in the Trash and when it goes <!-- card:kkZHoWMx -->
      - Why: on 20 Dec the email (/t e32c) told the owner to empty a 20.9 GB Trash if nothing in it is still needed, without saying what it was. 18 GB was one folder, digi-empire-side-copies-20261218-142225, and the 2-day low-space rule was due to remove it at about 14:23 the same day, so nothing needed him. The automatic ticket run cannot find out: macOS refuses ~/.Trash to anything launchd starts; only MacMaid Storage Check has access.
      - Build: in the email body list the Trash entries of 1 GB or more with their names, sizes and the time each reaches the 2-day rule. When what goes within 24 hours would lift free space back over the warning line, say that and do not ask for anything.
      - Also: deleted space did not come back while the local snapshot of 19 Dec 13:52 existed. tmutil thinlocalsnapshots at urgency 1 ran hourly and left it there; worth saying in the email when a snapshot is the reason.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:eolSGzJF -->
      `*****************************`
      STATUS is not fully accurate.
      \## Critical
      - “It asks at urgency 1 under the warning line and 4 only under the urgent one” — [storage_watch.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/storage_watch.py:366>) deliberately uses urgency 1 when thresholds are inverted, even below the urgent line.
      - “names the largest one of at least 1 GB” — [storage_watch.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/storage_watch.py:242>) excludes Trash, so it can name a smaller folder.
      \## Should-fix
      - “_Last updated: 2026-12-17_” — `storage_watch.py`, `README.md`, and `tests/test_storage_watch.py` changed on 2026-12-18.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:JQfkSP8I -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-19.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      `storage_watch.py:35` — With `Mail=30GB`, `_todo()` says “Look through Mail”; iPhone backups and Xcode receive the same unsafe advice, risking deletion of managed mail, backups, or archives. Fix: classify all three as app-state folders and test every protected label.
      \## Should-fix
      `storage_watch.py:262` — With only `Trash=4GB`, the alert says no large folder was measured despite listing 4GB. Fix: say no folder met the recommendation thresholds.
      - Next: close this tab — everything here is finished.
- [x] Click the Trash icon in the Dock, look through it for anything you still want, t <!-- card:bRUfJHJQ -->
      - Next: Click the Trash icon in the Dock, look through it for anything you still want, then click Empty in the top right of the Finder window and confirm. That should free about 20 GB.
      - Why: The main disk is still low (about 19 GB free now, down from 21.5 GB), and the fix is deleting files, which I can't do unattended.
      - From ticket /t e32c; its email is in the inbox under * NEEDS YOU
- [x] STATUS.md contradicts the repo after today's commits <!-- card:yzWlOU5y -->
      `*****************************`
      \## Critical
      - “**Test suite**: 663 tests, all passing, 0 skipped” — [tests/test_storage_watch.py](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/tests/test_storage_watch.py:763) adds eight cases; collection now finds 671 tests.
      \## Should-fix
      - “The body measures Trash, Downloads, Caches, Developer, iPhone backups, Mail, Desktop and Documents” — [storage_watch.py](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/storage_watch.py:38) also measures Chrome, Claude sessions, Codex, uv cache, and videoscribe.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:lPDDMmwJ -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-18.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      - `storage_watch.py:47-51,249` — With 20 GB free, Chrome at 30 GB and Trash at 4 GB, the action targets Chrome’s raw profile; deleting contents can lose profile data. Fix: provide folder-specific safe cleanup guidance and keep app-state paths diagnostic-only.
      - `storage_watch.py:352-355` — With warn=25, urgent=30 and 24 GB free, it runs `tmutil … 4`, potentially stopping an active backup at warning level. Fix: validate thresholds at runtime; use urgency 1 when inverted.
      - `storage_watch.py:233-251` — With only a 40 MB Downloads measurement, it directs “Look through Downloads (0.0 GB),” which cannot resolve low space. Fix: require a useful size floor.
      Direct probes reproduced the latter two; pytest could not start because the sandbox has no writable temporary directory.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:okfJZI91 -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-17.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      - `storage_watch.py:397`: If 20 GB is read, then another process frees 10 GB, MacMaid still requests deletion of 5 GB of irreversible local snapshots. Re-read free space immediately before calculating the purge amount; skip when the threshold is met.
      \## Should-fix
      - `storage_watch.py:29`: At 24 GB free during a backup, urgency 4 [stops that backup](https://derflounder.wordpress.com/2019/05/08/creating-managing-and-using-apple-file-system-snapshots-for-startup-drive-backups/); hourly repeats can prevent completion. Use urgency 1 for warnings and reserve 4 for urgent space.
      - `storage_watch.py:128`: Five new serial `du` calls can each time out after 120 seconds, delaying an urgent alert by 10 minutes. Give the complete scan one deadline or measure concurrently.
      - Next: run `$source-command-wrap` — this tab has changes not yet saved as a checkpoint.
- [x] Low-space email names the real big folders, not the Trash <!-- card:6Z1Y6E37 -->
      Ticket 2818, 16 Dec: disk has sat at 16-24 GB free since 6 Dec, below the 25 GB warn line, so the 24h re-alert fires daily. Each email steers to the Trash, which held <1 GB; emptying it plus pruning Playwright, Snagit and uv caches freed ~2 GB, and two local Time Machine snapshots hold deleted space until thinned. Real users the email never lists: ~/.local/state/videoscribe 15.5 GB, ~/.cache/uv ~15 GB, ~/.codex 18 GB (6 GB generated_images), Chrome Application Support 12 GB, ~/.claude/projects 20 GB.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:cKWHhLFQ -->
      `*****************************`
      STATUS.md is not fully accurate.
      \## Critical
      - “the hourly check first empties Trash entries…” — `storage_watch.py` now thins snapshots first.
      - “Below 25 GB free it shows a notification and…emails” — `storage_watch.py` returns without either when thinning restores enough space.
      \## Should-fix
      - “Test suite: 632 tests…” — `tests/test_storage_watch.py` and `tests/test_storage_watch_e2e.py` add ten cases, making the stated count and verification date stale.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:g4YFumUF -->
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      - “**Test suite**: 632 tests, all passing, 0 skipped” is outdated. Today’s changes added three tests in [tests/test_caches.py](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/tests/test_caches.py:145); the repository now collects 641 tests.
      - Next: close this tab — everything here is finished.
- [x] Low-space run thins local Time Machine snapshots first <!-- card:4FciwEZ4 -->
      - Next: at the storage check's low-space step, run tmutil thinlocalsnapshots / <bytes needed> 4 before emptying Trash or alerting.
      Found 16 Dec (ticket 2818): 15.5 GB deleted that morning stayed unavailable until a local snapshot was thinned; free went 16 -> 64 GB in one command. The external Time Machine backup is unaffected. Snapshots are re-made hourly, so this recurs.
      **Note 2026-12-16:** Done in d891e78 (pushed). The hourly check now thins local Time Machine snapshots before the low-space Trash emptying and the alert; the daily 7-day emptying is unchanged. 651 tests pass, Codex review resolved. Tested against a stand-in tmutil: not yet seen to run live from launchd.
- [x] Low disk: empty older Trash automatically before emailing <!-- card:CKHYAKvi -->
      Ticket cca0 (2026-12-11 01:56): 22.2 GB free, under the 25 GB warning, with 15 GB in the Trash, so MacMaid emailed Fred instead of fixing it. The Trash is kept 7 days on purpose because Claude sessions put deletions there as the undo. Change: when free space is under storage_warn_gb, empty Trash entries older than 2 days (oldest first) until back above the line, and email only if it is still low afterwards. Keep the 7-day rule when space is fine.
      **Note 2026-12-15:** Daytime re-run 2026-12-15: the full suite stalled again, at tests/test_caches.py (6% in, process in uninterruptible wait, 1.4s CPU in 10 min, kill ignored). Per the owner's decision the stall is now its own card; this card stays open until a full run is green.
- [x] Nightly clean can wait indefinitely on lsof while a network share is stalled <!-- card:6j42FXMP -->
      Raised from fAF91PCW, 2026-12-16. open_file_names() runs a machine-wide lsof. With rclone copying from /Volumes/E-kmm (SMB), lsof was seen in state U, sampled inside proc_pidfdinfo; fAF91PCW only narrowed lsof for the tests. In production subprocess.run has timeout=120, but after killing the child it waits for it to exit, and a process in state U may not exit. Not yet reproduced as a hung clean. Fix idea: Popen with a deadline that abandons the child and returns None (nothing offered), with a test using a child that ignores the kill.
- [x] Full test suite hangs at tests/test_caches.py (stuck file call) <!-- card:fAF91PCW -->
      2026-12-15 daytime re-run of 'pytest tests/' (card CKHYAKvi follow-up): 6% of 638 done, stopped inside tests/test_caches.py. After 10 min the process had 1.4s CPU and was in state U (uninterruptible wait; kill did not end it). Same pattern as the 2026-12-13 stall (~test 45, lstat never returns). The 2026-12-15 00:40 UTC run passed 638 in 2m22s, so the stall is intermittent. Find which path the test touches that blocks (likely a real directory under HOME or a mounted volume) and make the test use a temp dir. Raised from CKHYAKvi.
- [x] Codex review of today's commits — findings <!-- card:WIXNdLnq -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-09.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      - `.claude/skills/macmaid-module/SKILL.md:104` — Input: `make_result("Info","inform-only",items=[make_item("/Applications/X.app",1,"X")])`. The default action is `"trash"`, so the browser can delete X. Fix: require `action="none"` and test refusal.
      \## Should-fix
      - `.claude/skills/macmaid-module/SKILL.md:28` — If `a.bin` disappears between `is_file()` and `stat()`, the entire scan fails. Fix: catch `OSError` per entry.
      - `.claude/skills/macmaid-module/SKILL.md:38` — Two modules named `"Caches"` overwrite each other in the browser. Fix: require and test globally unique categories.
      - `.claude/skills/macmaid-module/SKILL.md:84` — A fresh file with `old_file_days=180` is incorrectly expected. Fix: backdate it and add a recent-file negative test.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:BpN4U4ul -->
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      - “Old Trash … permanently removes anything binned more than `trash_retention_days`…” — `cleaner.py` now refuses linked Trash folders and linked `.Trashes`.
      - “History: `history.py` appends JSON run records…” — `history.py` now locks concurrent writers and atomically replaces the file.
      - “information categories have no delete control” — `modules/base.py` now forces `inform-only` results to `action: "none"`; `tests/test_app.py` verifies server-side refusal.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:yb8W6O4V -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-10.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      - [cleaner.py:139](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/cleaner.py:139>) — Trash holds a recent `report.docx`; after opening, its path is swapped for a directory containing an old namesake. Path checks approve the old file, but descriptor-relative removal deletes the recent Trash copy. Fix: list, age-check, size, and delete through one anchored descriptor.
      - [cleaner.py:110](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/cleaner.py:110>) — `.Trashes` passes `lstat`, then is swapped for a symlink to `/victim`; `open` follows it and permanently empties `/victim/<uid>`. Fix: open `.Trashes` with `O_NOFOLLOW`, then open the UID relative to that descriptor.
      \## Should-fix
      None.
      Verification: 624 tests collected; full execution and Claude review were blocked by sandbox temp-file denial.
      - Next: close this tab — the review is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:srp39s0d -->
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      - “_Last updated: 2026-12-07_” — [.claude/skills/macmaid-module/SKILL.md](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/.claude/skills/macmaid-module/SKILL.md>) was added and corrected on December 8.
      - “**Project hygiene** (2026-07-09): `CLAUDE.md`, `.claude/settings.json`, and superpowers design docs added…” — the same file is now a project-owned module-authoring guide but is omitted. This is stale inventory, not a contradiction.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:zQVqZ2SW -->
      `*****************************`
      STATUS is not fully accurate.
      \## Critical
      - “the first run each day permanently removes…” — `storage_watch.py` waits until the first run from 02:00.
      - “the disk alert says so” — `storage_watch.py` omits this from banner-only alerts when email is disabled.
      \## Should-fix
      - “Test suite: 592 tests, all passing, 0 skipped” — `tests/test_storage_watch.py` and `tests/test_storage_watch_e2e.py` added cases; 613 tests now collect.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:HWpB2Llr -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-08.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      - `storage_watch.py:276`: A volume whose `.Trashes/<uid>` is a symlink to an old Documents folder passes `os.stat`; line 283 permanently deletes that folder’s entries. Fix: reject symlink roots with `lstat`, verify containment, and enforce the same no-follow check inside `cleaner.empty_trash()`.
      \## Should-fix
      - `storage_watch.py:289`: When the hourly check and 02:00 nightly clean record history concurrently, both rewrite the same JSON; one run is lost or the file becomes invalid. Fix: lock history updates and atomically replace the file.
      - Next: run `$source-command-go` — these defects need code changes.
- [x] Take macmaid-module skill into this project <!-- card:MIejKKak -->
      - Next: copy ~/.claude/skills/macmaid-module into .claude/skills here. Setup audit change 8 (General/setup-audit-2026-10-18.html): this skill is global but only this project uses it, and it loads into every Claude session's skill list. Copy it from ~/.claude/skills into this project's .claude/skills, commit, then tell a General or ~/.claude session to remove the global copy. Logged from General, which does not write into other projects.
- [x] Nightly clean can't open the Trash, so the 7-day auto-empty never runs <!-- card:legE0asj -->
      From ticket d9e3 (2026-12-07): owner keeps getting the 'only 22 GB free — empty the Trash' email and asked for MacMaid to empty the Trash regularly. It already should: config trash_retention_days=7, empty_trash() runs in the 02:00 --unattended clean. But every nightly log shows '[SAFE] Trash — 0 B · could not check: Trash (could not be opened), Trash on Ext Data (could not be opened)'. com.macmaid.nightly runs bare /Library/Frameworks/Python.framework/Versions/3.12/bin/python3, which has no Full Disk Access (STATUS: 'The nightly clean is unchanged and still cannot see Trash or Mail'). Fix: have --schedule build a launcher app for the nightly too, the same way 5YhIqK1s built 'MacMaid Storage Check.app' for the hourly alert, so FDA is granted to MacMaid alone, not to the shared Python. Then one owner step: tick it in System Settings > Privacy & Security > Full Disk Access. Verify: next 02:00 log shows a Trash size instead of 'could not be opened'. Context: on 2026-12-07 ~/.Trash held 6.6 GB, all binned 1-7 Dec (worktrees and clones trashed by Claude sessions, ~1 GB/day); free space 21 GB vs storage_warn_gb 25, so even an empty Trash only just clears the warning — the alert's action line could also say the Trash is emptied automatically once this lands.
- [x] 1 module(s) changed today with no test touching them <!-- card:oArcNtIO -->
      Changed today, and no test changed today imports or patches them:
      - tools/redproof_dev_junk.py
      a module counts as tested only if a test changed the same day imports it, names its path in a subprocess, is paired by name and directory with a test file (x_selftest.py beside x.py), or it declares a --selftest mode; this reports what nothing exercised today, not coverage
- [x] STATUS.md contradicts the repo after today's commits <!-- card:ZYNMBmTB -->
      `*****************************`
      STATUS has one contradiction and one stale claim.
      \## Critical
      - “three vendor caches … are added unconditionally” — [modules/dev_junk.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/dev_junk.py>) now excludes those caches when a running program has them open.
      \## Should-fix
      - “Test suite: 579 tests” — today added seven tests across `tests/test_browsers.py`, `tests/test_caches.py`, and `tests/test_dev_junk.py`, bringing the count to 586.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:XQT3V3j5 -->
      Codex adversarial review of everything committed to MacMaid on 2026-12-02.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      None.
      \## Should-fix
      - [cleaner.py:303](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/cleaner.py:303): Chrome opens `Cache/index` after scanning. The skip becomes `changed_paths`, so [reporter.py:94](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/reporter.py:94) falsely reports a change. Fix: add and report `in_use_paths`.
      - [modules/browsers.py:24](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/modules/browsers.py:24), [modules/dev_junk.py:557](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/modules/dev_junk.py:557): If `lsof` times out with existing Safari/pip caches, Browsers falsely says “in use” while Dev Junk silently reports 0 GB. Fix: treat `None` as an incomplete scan and count in-use paths only after success.
      - Next: close this tab — everything here is finished.
- [x] Nightly clean bins caches that running programs still have open <!-- card:DyKWqEf3 -->
      Seen 2026-12-01 (ticket f16f): after the 02:00 run, com.TechSmith.Snagit (its update installer is running from inside the Trash), com.apple.appleaccountd, com.apple.coreservices.uiagent and 4kdownload.com were in the Trash with files open by live processes (lsof +D ~/.Trash). Emptying the Trash would pull files from under them. Skip a cache folder that any process has open, with an e2e test.
- [x] 1 module(s) changed today with no test touching them <!-- card:VPJ5rR6C -->
      Changed today, and no test changed today imports or patches them:
      - reporter.py
      a module counts as tested only if a test changed the same day imports it, names its path in a subprocess, is paired by name and directory with a test file (x_selftest.py beside x.py), or it declares a --selftest mode; this reports what nothing exercised today, not coverage
- [x] STATUS.md contradicts the repo after today's commits <!-- card:LZmhJR13 -->
      `*****************************`
      STATUS has one contradiction and two stale descriptions.
      \## Critical
      - “if anything differs they are put back and reported as left alone.” [cleaner.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/cleaner.py:262>) can leave the tree in Trash and report an error when its original path contains new content.
      \## Should-fix
      - “**Cleaner**: send2trash (default) + permanent delete mode” omits [cleaner.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/cleaner.py:232>) using Cocoa for fingerprinted trees.
      - “**Test suite**: 566 tests” is stale: [tests/test_tree_state.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/tests/test_tree_state.py:151>) added nine cases; `aeb3b1d` records 575 passing.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:DeBUVK3d -->
      Codex adversarial review of everything committed to MacMaid on 2026-11-30.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      - `cleaner.py:253-266` — Input: permanent deletion while Mail holds a file open. A write after fingerprinting is permanently removed by `rmtree`. Fix: retain fingerprinted trees in Trash; never immediately delete them permanently.
      - `cleaner.py:260` — Input: Mail recreates its empty folder and holds its directory descriptor. `os.rename` replaces it; later writes enter an unlinked directory and vanish. Fix: use atomic no-replace rename; if occupied, leave the original in Trash and report it.
      \## Should-fix
      None.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:bqLAk868 -->
      `*****************************`
      \## Critical
      “Below 25 GB free it emails (`--action`) and shows a notification” — [storage_watch.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/storage_watch.py:204>) suppresses email when `email_report_to` is blank.
      \## Should-fix
      “**Results persistence**: unattended scan saves full results…” — [reviewer.py](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/reviewer.py:67>) also saves every browser-app scan.
      - Next: close this tab — everything here is finished.
- [x] Codex review of today's commits — findings <!-- card:eaHGHfj8 -->
      Codex adversarial review of everything committed to MacMaid on 2026-11-29.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      [cleaner.py:250](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/cleaner.py:250) — TOCTOU data-loss race. If `tree_state()` validates `~/Library/Mail`, then Mail adds `new.emlx` before line 273, the new message is moved despite never being scanned or confirmed. Fix: atomically rename the directory to staging before validating; restore it on mismatch, and trash only the unchanged staged tree.
      \## Should-fix
      None.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:ppcWzJ9C -->
      `*****************************`
      STATUS is not fully accurate.
      \## Critical
      - “18 mutants, all caught” — `tools/redproof_dev_junk.py` defines 26.
      - “Run `python main.py`…driven in a pseudo-terminal” — `tests/interactive_runner.py` forces `--terminal`; `main.py` defaults to the browser.
      - “README.md: setup, all CLI flags” — `README.md` omits public `--no-email` and `--review`, defined in `main.py`.
      - “under launchd macOS refuses…(no Full Disk Access)” — `STATUS.md` itself says the grant was verified.
      \## Should-fix
      - “Main orchestrator…flags…” — `main.py` also exposes `--terminal`, `--permanent`, `--unschedule`, and `--storage-check`.
      - “Test suite: 540 tests” — pytest collects 541; `tests/test_config.py` added the latest.
      - “browser review UI” — `main.py` now launches the full browser app by default.
      - Next: close this tab — everything here is finished.
- [x] 2 module(s) changed today with no test touching them <!-- card:al3DokVu -->
      Changed today, and no test changed today imports or patches them:
      - modules/ios_backups.py
      - tools/redproof_dev_junk.py
      a module counts as tested only if a test changed the same day imports it, names its path in a subprocess, is paired by name and directory with a test file (x_selftest.py beside x.py), or it declares a --selftest mode; this reports what nothing exercised today, not coverage
- [x] Codex review of today's commits — findings <!-- card:fWPy76MU -->
      Codex adversarial review of everything committed to MacMaid on 2026-11-28.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      - `cleaner.py:139`, `modules/base.py:113` — Input: Mail contains a 2030-dated file; another file changes from 2025 to 2026 after scanning. The maximum mtime remains 2030, so the whole Mail folder can still be trashed. Fix: compare a strict tree fingerprint and refuse unreadable entries.
      \## Should-fix
      - `tools/redproof_dev_junk.py:151,223,233` — Three mutation anchors no longer match current code, so those safety mutants never run. Fix: update the anchors and add an anchor-validation gate.
      - `config_cli.py:50`, `storage_watch.py:198` — Setting `email_report_to` to `""` still sends low-disk mail through the global default recipient. Fix: skip email deliberately and record the notification as delivered.
      - `reviewer.py:224` — A browser cleanup receiving `PermissionError` reports it transiently but never writes the error log. Fix: pass every browser `CleanResult` through the shared error logger.
      - `storage_watch.py:193` — Partially unreadable Apple caches trigger instructions to grant Full Disk Access even after it is granted. Fix: show that advice only for wholly blocked Trash, Mail, or backup folders.
      - `scheduler.py:125` — If moving the launcher to Trash fails, `--unschedule` crashes after deleting both schedules, leaving an FDA-enabled app behind. Fix: catch and report the partial failure explicitly.
      - Next: close this tab — everything here is finished.
- [x] Merge the `CleanUp` project — absorb `CC Dev/CleanUp/cleanup.py` (Downloads <!-- card:3yHbtDtc -->
      **✔ Decided 2026-11-27:** A — Switch over now: turn the Downloads module on, remove the 06:00 job, retire the CleanUp project. Right pick because the blocking fix has landed and the old rules are copied exactly. If anything looks wrong, the old script is still on disk and its schedule can be put back.
      auto-cleaner with Finder-tag protection, 24h guard, notifications) as a new MacMaid
      module, then retire the standalone CleanUp project.
- [x] Consider packaging for pip / Homebrew. <!-- card:iR9xDyTm -->
      **✔ Decided 2026-11-27:** C — Do not package it. Remove the unused command entry and close the card. Right if running it from the project folder is fine, since the nightly job already works that way.
- [x] Codex review of today's commits — findings <!-- card:8YIyT25R -->
      Codex adversarial review of everything committed to MacMaid on 2026-11-27.
      Read-only review: Codex proposed nothing and changed nothing.
      `*****************************`
      \## Critical
      - [modules/downloads.py:80](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/downloads.py:80>), [modules/trash.py:44](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/trash.py:44>), [cleaner.py:96](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/cleaner.py:96>) — A 30-day-old `report.pdf` moved tonight is permanently purged next night because Trash age reuses its mtime. Fix both Trash checks to use recorded Trash-arrival time.
      - [modules/dev_junk.py:311](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/dev_junk.py:311>) — After package A caches “clean,” editing `B/src/app.js` can still let B’s `node_modules` be deleted. Revalidate repository activity immediately before cleaning.
      - [reviewer.py:369](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/reviewer.py:369>) — Selecting the single Mail row moves all `~/Library/Mail`, including local-only messages, after a generic confirmation. Exclude Mail or explicitly confirm whole-folder/local-mail loss.
      - [modules/downloads.py:35](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/downloads.py:35>) — Red-tagging `~/Downloads` itself fails to protect any child. Include the root in ancestor checks.
      \## Should-fix
      - [config_cli.py:197](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/config_cli.py:197>) — With urgent=30 and warn=20, setting `old_file_days=90` preserves the invalid pair. Run cross-setting validation after every mutation.
      - [modules/dev_junk.py:296](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/dev_junk.py:296>) — An old untracked million-file build tree can stall the nightly scan indefinitely. Apply a traversal deadline and fail closed.
      - [main.py:165](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/main.py:165>) — Delete an old duplicate under Large Files; Duplicates still offers it because review moves are not accumulated. Extend `moved_paths` in the review branch.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:n6reLqqF -->
      `*****************************`
      Not accurate; audited the seven listed commits at HEAD `764a321`, excluding staged work.
      \## Critical
      - “Moved to `CC Dev/_running/MacMaid`” — the live LaunchAgent plist and MacMaid app executable point to `CC Dev/MacMaid`.
      - “`--unschedule` … first” — `scheduler.py` unloads before loading.
      - “Add a `config` subcommand” — `main.py` and `config_cli.py` implement it.
      - “Extend `--review` … every trashable `risk=review` module” — committed `main.py` still whitelists two categories; `reviewer.py` lacks Mail/iOS handling.
      - “345 tests” — committed `tests/*.py` collect 337; the dirty tree collects 352.
      \## Should-fix
      - “181/181” and “all 14 modules” — `tests/*.py` and `main.py` now show 337 and 15.
      - Next: close this tab — everything here is finished.
- [x] STATUS.md contradicts the repo after today's commits <!-- card:dcH8rFvw -->
      \## Critical
      > - **`dev_junk` installed-software guard** (2026-09-01): the sweep offers an artefact only when git tracks matching evidence directly in its parent directory, plus deny-lists for install locations and `.app`/`.framework` bundles. Fixes the 2026-08-30 incident where the daily run stripped `node_modules` from six installed VS Code extensions and was also targeting the Codex CLI runtime. Measured on the real roots: 1311 artefacts offered before, 291 now — 527 under `$HOME` down to 1, while 7.32 GB of the original 7.42 GB of genuine project junk is still offered. Failures (no git, hang, exhausted budget) are declined and counted into the result's suggestion. Rule + accepted trade-offs: `CLAUDE.md`
      [modules/dev_junk.py](/Volumes/Ext%20Data/VSC%20Projects/CC%20Dev/MacMaid/modules/dev_junk.py:252) contradicts the universal claim. `scan()` adds Xcode DerivedData, the pip cache, and the npm cache unconditionally, bypassing the git-evidence guard, deny-lists, and even `is_removable()`.
      \## Should-fix
      None. The 181-test count and the remaining newly documented trade-offs agree with the landed commits.
- [x] Disk alert can't measure Trash, Caches, Mail, Documents or iPhone backups <!-- card:5YhIqK1s -->
      Ticket 27e3 (2026-11-24 16:35): the low-disk alert listed five of seven folders as 'could not be measured', so it pointed at nothing — Trash alone held 30 GB. Likely the scheduled run lacks Full Disk Access for ~/.Trash and ~/Library. Also: the alert should mention Time Machine local snapshots — deleting 25 GB freed nothing until they were thinned (17 → 58 GB free).
      **Note 2026-11-27:** Built: hourly check now runs ~/.local/share/MacMaid Storage Check.app (only runs the check; fixed environment; hardened runtime). Probed from launchd 2026-11-27: Trash, Mail, iPhone backups still blocked — waiting on the Full Disk Access grant to that app (System Settings > Privacy & Security > Full Disk Access > + > Cmd+Shift+G, paste the path). Then Claude re-probes and closes this card.
      **Note 2026-11-27:** Verified 2026-11-27 from launchd after the grant: Trash 10.1 GB, Mail 0.3 GB, iPhone backups 0.0 GB measured; Caches partly (Apple-protected). Hourly agent exits 0.
- [x] Full browser UI — move the entire scan/report/clean flow into the browser (replace <!-- card:lniVMHcS -->
      **✔ Decided 2026-11-27:** A — Full plan, as recommended. Running MacMaid opens the browser, with a Scan button and progress for each category. You can select junk and review items and move them to the Trash. Emptying old Trash needs its own confirmation. The old terminal screens stay behind a --terminal switch as a fallback. Permanent delete stays terminal-only. Right pick if you want the whole flow in the browser and still want a way back.
      the Rich terminal output), surfacing all modules, not just Large & Old Files.
      **Note 2026-11-27:** Built 1A 2A 3A in 4286b15 (pushed): python main.py opens the browser app — scan with progress, summary, every category, Trash-only deletes, old Trash emptied behind its own confirm; --terminal keeps the old flow. Also fixed Duplicates hanging 30 min on iCloud-only files. Try it: python main.py
- [x] Codex review of today's commits — findings <!-- card:tP8RVqby -->
      Codex adversarial review of everything committed to MacMaid on 2026-09-02.
      Read-only review: Codex proposed nothing and changed nothing.
      \## Critical
      - [modules/dev_junk.py:34](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/dev_junk.py:34>) — VS Code Insiders paths are absent from the deny-list. With `HOME=/Users/alice`, a source-installed extension at `~/.vscode-insiders/extensions/acme.ext` containing a tracked `package.json` and `node_modules/loader.js` passes the Git check; unattended cleanup then trashes its dependencies and breaks the extension. Add `/.vscode-insiders/` and `/.vscode-server-insiders/` to `INSTALLED_SOFTWARE_MARKERS`, with tracked-checkout regression tests for both.
      \## Should-fix
      - [modules/dev_junk.py:173](</Volumes/Ext Data/VSC Projects/CC Dev/MacMaid/modules/dev_junk.py:173>) — the regex expects `pypy-…`, but PyPy uses tags such as `pypy39` without a hyphen ([Debian’s PyPy source](https://sources.debian.org/patches/pypy3/7.3.5%2Bdfsg-2%2Bdeb11u2/multiarch/)). Given tracked `mod.py` and `__pycache__/mod.pypy39.pyc`, `_source_of()` returns `mod.pypy39.py`, so the cache is never offered; one PyPy entry also blocks a mixed CPython/PyPy cache wholesale. Recognize `pypy\d+` tags and add tests for loose and `__pycache__` bytecode.
- [x] Interactive prompts default to Yes; dev_junk reads dev_scan_paths at import <!-- card:RHA8A2iF -->
      Found 2026-11-27 while running card 4J1ymHNX end to end. (1) Every interactive prompt defaults to Yes, so a stray Enter permanently empties old Trash or moves a reviewed file: consider default No, at least for Empty Trash and the per-file prompts. (2) modules/dev_junk.py:10 sets DEV_SCAN_PATHS from config at import, against the project rule that config is read inside scan().
- [x] config show/get: flag urgent above warn; ignore logs/ and state/ <!-- card:SnwKikx6 -->
      From the second review of 5e749d2. (1) config show and get do not flag a hand-edited storage_urgent_gb above storage_warn_gb, although ordinary writes are refused; mark it INVALID on the read path. (2) The untracked logs/ and state/ run files from the unattended runner are not in .gitignore; add /logs/ and /state/.
- [x] Low-storage warning: alert when the main disk drops below ~25 GB free <!-- card:XdqURsS7 -->
      Why: on 2026-11-05 the Data volume hit 99% full (4.7 GB free). macOS cache-purging (CacheDelete via RunningBoard) then kept force-quitting apps to reclaim space — RoboForm was killed 4 times in two days and relaunched locked each time, forcing re-login 5-7x a day. 72 GB was sitting in the Trash. disk_health.py already reads 'Volume Free Space' but only prints it, with no threshold, and only on the nightly run. Want: a threshold check (warn ~25 GB, urgent ~10 GB) run more often than nightly (e.g. hourly LaunchAgent or its own light check), alerting via mailgate --urgent / a macOS notification, naming the top space users (Trash size first). Also worth flagging: CacheDeleteAppContainerCaches terminations in the unified log are the early sign.
- [x] Run `python main.py` interactively end-to-end — needs a manual terminal <!-- card:4J1ymHNX -->
      (questionary uses the TTY directly, can't be driven headless).
- [x] config command: two review should-fixes <!-- card:eW3NcMyn -->
      From the review of 764a321 (config_cli.py): (1) check urgent <= warn on every change, not only when a threshold key changes, without blocking the way to clear a bad value; (2) refuse an empty path list or a ~name that does not resolve, since the scanners fall back to defaults or skip them.
- [x] Review server does not check the Host header or a per-session secret <!-- card:Sc0NjFwm -->
      From the Codex review of N1G8HJ0O (2026-11-27). /api/delete now reaches the Mail folder and phone backups. Cross-site JSON posts are blocked by the browser preflight, but DNS rebinding is not: check Host is localhost on every request, and add a per-session secret to delete, reveal and quit.
- [x] Trash scan says nothing is old when it could not check the Trash <!-- card:WNAOOKwI -->
      [claude] Found while fixing guPNotLn. If the Trash cannot be listed (the nightly job may not be allowed to read ~/.Trash, see 5YhIqK1s), or an entry has no recorded binned date or cannot be fully read, the Trash module counts it as 0 and says nothing has been in the Trash long enough. It should say how much could not be checked.
- [x] Trash emptying ages files by last-modified date, not by when they were binned <!-- card:guPNotLn -->
      cleaner.empty_trash() and modules/trash.reclaimable_size() compare the entry mtime with trash_retention_days. Moving to Trash keeps the old mtime, so a file last edited over 7 days ago can be permanently deleted by the next 02:00 run (large files, duplicates, Downloads files). Found by reading the code on 2026-11-27 while merging CleanUp. Not checked: whether the nightly job can list ~/.Trash at all. Fix so the 7 days count from when the item was binned, failing closed when that is unknown.
- [x] Extend `--review` + the email review link to other `risk=review` modules beyond <!-- card:N1G8HJ0O -->
      Large & Old Files and Duplicates, if any are added.
- [x] Add a `config` subcommand or interactive config editor. <!-- card:EyNoGPT2 -->
- [x] Test the Duplicates tab end-to-end in the browser UI: filter, sort, select, <!-- card:js35p4gA -->
      Move to Trash. UI confirmed loading (31,441 items) but the deletion flow has not
      been manually exercised.
- [x] Review UI and its email render at 11-12px <!-- card:5hkxisKU -->
      Next action: raise reviewer.py:150 (11px, the local self-review UI for flagged large files) and main.py:225 (12px, the Review Large Files email Fred receives).
      The global floor was raised 20px -> 24px on 2026-09-03 and Fred confirmed it 2026-09-04 for all projects. Both surfaces are read by him, so both are in scope. Only 2 files.
      Measure the rendered output with ~/.claude/skills/dashboard-ui/test_contrast_static.py (needs a venv with playwright), which now exits 1 on a breach rather than printing one. Worked example: CC Dev/Claude Usage 6f26511.
- [x] dev_junk: close the two residuals Codex left PARTIAL <!-- card:OpCUFRxY -->
      Follow-up to EEob21sz (fixed in 3f3ca9f). Neither is a live risk — both under-clean rather than over-clean — so they were deliberately left out of that diff rather than landing new surface unreviewed at the end of a long session.
      - Nested untracked activity is invisible. _worked_on_recently() stats the project directory and its immediate entries; work buried in a subdirectory shows up only if it is committed or is a tracked modification. Fix: run 'git status --porcelain -unormal' instead of -uno (git collapses an untracked directory to a single entry, so the listing stays small even where node_modules is not gitignored), stat each reported path and count only ones written inside the window. Needs the repo root to resolve status paths, which is one 'rev-parse --show-toplevel' per candidate.
      - That same rev-parse then lets the age and status answers be cached by REPOSITORY ROOT instead of by candidate parent — Codex's optional finding 7. On SiteBuilder that is 22 git calls instead of 40.
      - A project that is only ever RUN, never written to, can still be reclaimed. That is the feature as chosen (dormant-only automatic, over review-only) and is documented in CLAUDE.md — listed here so it is not rediscovered as a bug.
      Add a mutant for each in tools/redproof_dev_junk.py and keep the 14 that are there passing.
- [x] 1 module(s) changed today with no test touching them <!-- card:0KaAvcWu -->
      Changed today, and no test changed today imports or patches them:
      - tools/redproof_dev_junk.py
      a module counts as tested only if a test changed the same day imports it, names its path in a subprocess, is paired by name and directory with a test file (x_selftest.py beside x.py), or it declares a --selftest mode; this reports what nothing exercised today, not coverage
- [x] Skills check: bring macmaid-module home from the global skills <!-- card:Xpa2vzeU -->
      Global skills check (2026-09-14, owner answer 24A): this project's skills only apply here but sit in the global ~/.claude list and load in every project. During this project's skills-check batch, move them into this repo's .claude/ and re-key them in ~/.claude/skill-audit/descriptions.json. Method and state: ~/.claude/skill-audit/BATCHES.md
- [x] Raise self-viewed pages to the new 24px font floor <!-- card:z812i0dY -->
      Sweep this repo's own HTML/CSS for text below 24px and raise it, then re-measure in a real browser (computed style), not in the stylesheet.
      Why: the owner raised the global font floor from 20px to 24px on 2026-09-03. ~/.claude/skills/dashboard-ui/tokens.css, its test_contrast.py / test_contrast_static.py (MIN_PX now 24.0), md2pdf (MD2PDF_SCALE default 1.2) and the global `show` command have all moved. This repo carries its own copies of the old 20px numbers, so pages rendered from here are now below the floor.
      Scope check FIRST: client-facing pages are exempt — they follow the client's own design system and type scale. Only pages the owner personally reads (dashboards, reports, ops/status pages, internal tools, generated review pages) are in scope. If everything here is client-facing, close this card saying so.
      Blocks nothing, but every self-viewed page this repo renders is under-sized until done.
- [x] dev_junk trashes node_modules inside installed software (broke 6 VS Code extensions) <!-- card:mEU9eLek -->
      Root cause verified 2026-09-01. modules/dev_junk.py walks dev_scan_paths (~/ and /Volumes/Ext Data) and trashes EVERY node_modules it finds, with no exclusion for installed software. On 2026-08-30 16:14 it stripped node_modules from 5 VS Code extensions in ~/.vscode/extensions, which is why Code Spell Checker threw 'Configuration Loader Error: Failed to resolve @cspell/dict-en-gb/cspell-ext.json'. Also truncated: esbenp.prettier-vscode, peakchen90.open-html-in-browser, yzane.markdown-pdf, streetsidesoftware.code-spell-checker. All 5 restored by hand from marketplace VSIXs; they will break again on the next run. Today's scan ALSO lists 10 node_modules under hidden ~ dirs including ~/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules and ~/.codex/plugins/... - i.e. it can break the Codex CLI runtime that gates every commit on this machine. Fix: add an exclusion list to dev_junk (skip any node_modules whose path contains an installed-software root: ~/.vscode, ~/.vscode-insiders, ~/.cursor, ~/.codex, ~/.cache, ~/.npm/_npx, ~/Library/Application Support, /Applications), or better, only offer a node_modules whose parent dir contains a package.json AND sits under a git working tree. Regression test: assert a node_modules planted under ~/.vscode/extensions/<x>/ is NOT returned by dev_junk.scan().
      UPDATE 2026-09-01: a SIXTH extension was also stripped and was nearly missed. The first audit used `du`, which counts disk blocks, and scored ms-python.python at 97%; measured as the sum of file sizes it is 76%, with 7.4 MB of node_modules gone from out/client/node_modules — nested, so a top-level check misses it too. All six restored; see CC Dev/General/vscode-extensions-stripped-by-macmaid.md.
- [x] Nightly sweep trashes node_modules in live dev projects <!-- card:EEob21sz -->
      Next action: exclude a node_modules whose sibling package.json is TRACKED by git, or add a per-project opt-out file, then re-run the dev_junk scan and confirm the DeckForge path is no longer offered.
      - Measured 2026-09-08 from the Google Slides (DeckForge) project: remotion/node_modules has now vanished EIGHT times. The test suite came back 27 failed / 13 errors, every failure tracing to "Remotion is not installed".
      - Mechanism: com.macmaid.nightly (02:00, deferred to wake) runs main.py --unattended. config.json dev_scan_paths includes /Volumes/Ext Data; modules/dev_junk.py TARGET_DIRS includes node_modules and returns risk=safe / action=trash; main.py unattended_mode auto-cleans every safe item with no confirmation.
      - The 2026-09-01 guard is what SELECTS DeckForge rather than sparing it: it keeps a node_modules only when git tracks a manifest beside it, and remotion/package.json is tracked. Genuine live projects are exactly the case being deleted.
      - It goes to the volume Trash (/Volumes/Ext Data/.Trashes/501/, not ~/.Trash), and MacMaid empty_trash permanently deletes past trash_retention_days=7 -- which is why earlier searches of ~/.Trash found nothing.
      - Cost each time: npm ci, plus a red suite that reads like a code regression until someone checks.
      - It will happen again at the next nightly run until this lands.
      Raised by the Google Slides /dispatch cycle 2026-09-08. Cross-project: logged here, not built there.
- [x] Nightly cache sweep bins ~/Library/Caches/ms-playwright and breaks every Playwright test run <!-- card:fuPhf3U8 -->
      Found 2026-09-14 from seomachine. modules/caches.py trashes EVERY entry under ~/Library/Caches with no protected list, and com.macmaid.nightly runs it at 02:00. ms-playwright (the Playwright browser binaries, ~500 MB) has landed in ~/.Trash 18 times ('ms-playwright HH-MM-SS-mmm' copies; mac-maid.log also lists ms-playwright-mcp). Each time, seomachine's suite loses ~150 browser tests (128 failed + 25 errors + 26 skipped on 2026-09-14) and its commit gate refuses the run, so night runs cannot land work. It is not junk: reinstalling means a fresh download and a Playwright-version match.
      Next action: add a protected-names list to the caches module (at minimum ms-playwright and ms-playwright-mcp; worth checking the same for other tool-owned caches such as pip wheels in use, uv, Homebrew downloads), skip those entries in _scan_cache_dir, and add a test that a protected entry is never offered. Verify: after the next 02:00 run, ~/Library/Caches/ms-playwright still exists.
      Restored by hand 2026-09-14 from the newest Trash copy (chromium-1208).
