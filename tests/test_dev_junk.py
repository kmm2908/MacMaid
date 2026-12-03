import os
import subprocess
import time
from unittest.mock import patch

from modules import dev_junk
from modules.dev_junk import scan

# Fixture repositories are back-dated past the dormancy window, so these tests
# keep testing the installed-software discriminator rather than liveness. The
# offset is derived from the production constant, not restated, so the fixtures
# cannot drift away from the rule they are meant to sit outside of.
_FIXTURE_COMMIT_AGE = (dev_junk.DORMANT_DAYS_DEFAULT + 30) * 86400


def _git(cwd, *args):
    """Fixture creation only — see tests/conftest.py."""
    stamp = f"{int(time.time() - _FIXTURE_COMMIT_AGE)} +0000"
    env = dict(
        os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
        GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp,
    )
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=Test", *args],
        cwd=cwd, check=True, capture_output=True, text=True, env=env,
    )


def _repo(root):
    _git(root, "init", "-q")
    with open(os.path.join(root, "README.md"), "w") as f:
        f.write("# repo\n")
    _git(root, "add", "README.md")
    _git(root, "commit", "-qm", "init")


def _config_with_root(root: str):
    real = dev_junk.cfg.get
    return lambda key: [root] if key == "dev_scan_paths" else real(key)


def _patched(tmp_path):
    return [
        patch("modules.dev_junk.cfg.get", _config_with_root(str(tmp_path))),
        patch("modules.dev_junk.XCODE_DERIVED", str(tmp_path / "xcode")),
        patch("modules.dev_junk.PIP_CACHE", str(tmp_path / "pip")),
        patch("modules.dev_junk.NPM_CACHE", str(tmp_path / "npm")),
    ]


def _scan(tmp_path):
    patches = _patched(tmp_path)
    for p in patches:
        p.start()
    try:
        return scan()
    finally:
        for p in patches:
            p.stop()


def _age_out(*paths: str) -> None:
    """Dormancy now also asks whether the files were touched recently, so a
    fixture built one millisecond ago reads as live work. Back-date it to the
    same point as the commits, and these tests keep testing what they are for."""
    stamp = time.time() - _FIXTURE_COMMIT_AGE
    for p in paths:
        os.utime(p, (stamp, stamp))


def test_finds_node_modules(tmp_path):
    _repo(str(tmp_path))
    proj = tmp_path / "myproject"
    (proj / "node_modules").mkdir(parents=True)
    (proj / "package.json").write_text("{}")
    _git(str(tmp_path), "add", "myproject/package.json")
    _git(str(tmp_path), "commit", "-qm", "add myproject")
    (proj / "node_modules" / "dep.js").write_text("x")
    _age_out(str(proj / "package.json"), str(proj / "node_modules" / "dep.js"),
             str(proj / "node_modules"), str(proj))

    labels = [i["label"] for i in _scan(tmp_path)["items"]]
    assert any("node_modules" in l for l in labels)


def test_finds_pycache(tmp_path):
    _repo(str(tmp_path))
    pc = tmp_path / "src" / "__pycache__"
    pc.mkdir(parents=True)
    (tmp_path / "src" / "mod.py").write_text("x = 1\n")
    _git(str(tmp_path), "add", "src/mod.py")
    (pc / "mod.cpython-311.pyc").write_bytes(b"bytecode")

    labels = [i["label"] for i in _scan(tmp_path)["items"]]
    assert any("__pycache__" in l for l in labels)


def test_result_is_safe(tmp_path):
    result = _scan(tmp_path)
    assert result["risk"] == "safe"
    assert result["category"] == "Dev Junk"


def test_scan_leaves_out_a_static_cache_a_running_program_has_open(tmp_path):
    from modules import dev_junk
    pip, npm = tmp_path / "pip", tmp_path / "npm"
    for d in (pip, npm):
        d.mkdir()
        (d / "blob").write_bytes(b"x" * 512)
    with patch("modules.dev_junk.XCODE_DERIVED", str(tmp_path / "xcode")), \
         patch("modules.dev_junk.PIP_CACHE", str(pip)), \
         patch("modules.dev_junk.NPM_CACHE", str(npm)), \
         patch("modules.dev_junk.cfg.get", _config_with_root(str(tmp_path / "nowhere"))), \
         open(pip / "blob", "rb"):
        result = dev_junk.scan()

    assert [i["label"] for i in result["items"]] == ["npm"]
    assert result["items"][0]["meta"] == {"skip_if_open": True}


def _scan_static_caches(tmp_path, **patches):
    pip, npm = tmp_path / "pip", tmp_path / "npm"
    for d in (pip, npm):
        d.mkdir()
        (d / "blob").write_bytes(b"x" * 512)
    with patch("modules.dev_junk.XCODE_DERIVED", str(tmp_path / "xcode")), \
         patch("modules.dev_junk.PIP_CACHE", str(pip)), \
         patch("modules.dev_junk.NPM_CACHE", str(npm)), \
         patch("modules.dev_junk.cfg.get", _config_with_root(str(tmp_path / "nowhere"))), \
         patch("modules.dev_junk.open_file_names", **patches):
        return dev_junk.scan()


def test_scan_that_cannot_read_open_files_reports_itself_incomplete(tmp_path):
    result = _scan_static_caches(tmp_path, return_value=None)

    assert result["items"] == []
    assert "incomplete: open files could not be read, so 2 tool cache folder(s) were not offered" in result["suggestion"]
    assert "in use" not in result["suggestion"]


def test_scan_counts_the_static_caches_left_out_as_in_use(tmp_path):
    held = os.path.realpath(tmp_path / "pip" / "blob")
    result = _scan_static_caches(tmp_path, return_value=[held])

    assert [i["label"] for i in result["items"]] == ["npm"]
    assert "(1 in use by a running program, left out)" in result["suggestion"]
    assert "could not be read" not in result["suggestion"]
