# Empty old Trash from a process that can see it — card legE0asj

## Problem
The 02:00 clean runs bare Python, which has no Full Disk Access, so every night the Trash module
reports "could not be opened" and the 7-day emptying never happens. Only
`MacMaid Storage Check.app` holds Full Disk Access, and the 2026-11-27 decision (card 5YhIqK1s)
was to keep the nightly clean on Python without it.

Measured 2026-12-07: 20 GB free against a 25 GB warning; `~/.Trash` held 6.6 GB, all binned
1–7 December. Emptying only what is over 7 days old would free little today, so the warning
email will continue for now, whichever option is picked.

## Options

**A — A second launcher app for the whole nightly clean.** `--schedule` builds `MacMaid Nightly.app`
on the same pattern, and com.macmaid.nightly runs it. You turn on one Full Disk Access switch.
Every nightly module then sees protected folders, so the process that deletes things gets the
widest access. It reverses the 2026-11-27 choice.

**B — Add an "empty old Trash" command to the Storage Check app.** A new 02:00 agent runs it.
The process with access only ever checks storage or empties old Trash. Adding the command
rebuilds the app, so macOS drops its grant and you turn the switch on again.

**C — The hourly storage check empties old Trash once a day (recommended).** This is a Python-only
change behind the existing app, so it needs no rebuild and no new grant. A state file limits
emptying to the first hourly run after 02:00. It reuses `cleaner.empty_trash()` and its
retention rules (Date Added, fail closed) as they stand. It does give the alert job a delete
step, and it writes to the history and error logs as the nightly does.

Recommendation: **C**. It is the only option that needs nothing from you, and it gives no new
process any access. The accepted residual for the Storage Check app (anything running as you can
edit the Python it runs) is unchanged.

## Next step once chosen
C: add the daily emptying to `storage_watch.check()`, with a state key `trash_emptied_on` and
an e2e test through `main.main(["--storage-check"])` using a throwaway Trash. Change the alert's
action line to say old Trash is now emptied daily. A/B: extend `fda_launcher` and `scheduler`,
re-run `--schedule 02:00`, and then you turn the switch on.

## Success criteria
1. An item binned more than `trash_retention_days` ago is removed by `--storage-check` run
   through `main.main()`; an item binned more recently is left alone.
2. A second `--storage-check` run the same day removes nothing (once-a-day guard).
3. If the Trash cannot be listed, nothing is removed and the error log says so.
4. The full test suite passes and `tools/redproof_dev_junk.py` still reports every mutant caught.
5. Proof from launchd: a one-off agent runs the Storage Check app and its log shows a Trash size,
   not "could not be opened".
