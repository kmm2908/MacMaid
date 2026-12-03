from io import StringIO
from unittest.mock import patch
from reporter import format_size, build_summary_text

def test_format_size_bytes():
    assert format_size(512) == "512 B"

def test_format_size_mb():
    assert "MB" in format_size(5 * 1024 * 1024)

def test_format_size_gb():
    assert "GB" in format_size(2 * 1024 ** 3)

def test_build_summary_text():
    from cleaner import CleanResult
    r = CleanResult(moved=5, errors=1, bytes_freed=1024 * 1024 * 50)
    text = build_summary_text(r)
    assert "5" in text
    assert "50" in text  # 50 MB
    assert "error" in text.lower()

def test_build_summary_text_points_at_the_error_log_when_errors_occur():
    from cleaner import CleanResult
    text = build_summary_text(CleanResult(moved=1, errors=3))
    assert "mac-maid-error.log" in text

def test_build_summary_text_reports_skipped_duplicates():
    from cleaner import CleanResult
    text = build_summary_text(CleanResult(moved=2, skipped=7))
    assert "7" in text
    assert "skip" in text.lower()

def test_build_summary_text_silent_when_nothing_skipped_or_failed():
    from cleaner import CleanResult
    text = build_summary_text(CleanResult(moved=2, bytes_freed=10))
    assert "skip" not in text.lower()
    assert "error" not in text.lower()


def test_summary_separates_a_changed_path_from_a_duplicate():
    """Two different reasons for not deleting something. Reporting both as
    'duplicate or already-covered' hides the one that matters."""
    from cleaner import CleanResult
    from reporter import build_summary_text

    text = build_summary_text(CleanResult(
        moved=1, bytes_freed=10, skipped=2,
        changed_paths=["/tmp/proj/node_modules"],
    ))

    assert "Left alone: 1 path(s) changed between the scan and the clean" in text
    assert "Skipped: 1 duplicate or already-covered path(s)" in text


def test_summary_says_nothing_about_skips_when_there_were_none():
    from cleaner import CleanResult
    from reporter import build_summary_text

    text = build_summary_text(CleanResult(moved=1, bytes_freed=10))

    assert "Left alone" not in text
    assert "Skipped" not in text


def test_print_results_shows_bracketed_text_as_written():
    import reporter
    from modules.base import make_item, make_result
    broken = make_result("Caches", "safe", suggestion="Error: [Errno 1] not permitted")
    named = make_result("Large", "review", items=[make_item("/x", 1, "a [/b] :cd: file")])
    out = StringIO()
    with patch.object(reporter, "console", reporter.Console(file=out, width=200)):
        reporter.print_results([broken, named])
    assert "[Errno 1] not permitted" in out.getvalue()
    assert "a [/b] :cd: file" in out.getvalue()


def test_item_detail_shows_the_kept_copy_name_in_full():
    import reporter
    from modules.base import make_item
    item = make_item("/x", 1, "copy", meta={"duplicate_of": "/m/movie [final].mkv"})
    out = StringIO()
    with patch.object(reporter, "console", reporter.Console(file=out, width=200)):
        reporter.print_item_detail(item)
    assert "/m/movie [final].mkv" in out.getvalue()


def test_summary_says_an_open_path_was_left_alone_not_that_it_changed():
    from cleaner import CleanResult
    from reporter import build_summary_text

    text = build_summary_text(CleanResult(skipped=1, in_use_paths=["/tmp/Chrome"]))

    assert "Left alone: 1 path(s) open in a running program, or open files could not be read" in text
    assert "changed between" not in text
    assert "Skipped" not in text
