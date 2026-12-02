"""Tests of the `local-path` category of tools/cassette_check.py. Run: uvx pytest tools/tests"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cassette_check as cc  # noqa: E402

CASES = "components/ex-foo/tests/functional/01_fail/source/data/cassettes"
LOGS = f"{CASES}/logs.json"
REQUESTS = f"{CASES}/requests.json"


def found(text):
    return list(cc.local_path_offsets(text))


@pytest.mark.parametrize(
    "text",
    [
        '"/Users/someone/a/b.py"',
        "  File /home/someone/dev/c.py",
        "file:///home/someone/f",
        '"C:\\\\Users\\\\someone\\\\Desktop\\\\f"',
        "C:/Users/someone/f",
        "c:\\users\\someone\\f",
        '"C:\\\\Users\\\\Jane Doe\\\\dev\\\\c.py"',
        '"/Users/Andr\\u00e9/dev/c.py"',
        "/Users/Andr\u00e9/dev/c.py",
    ],
)
def test_flagged(text):
    assert found(text)


@pytest.mark.parametrize(
    "text",
    [
        "https://api.example.com/scim/v2/Users/abc/groups",
        "https://h.example.com/Users/abc/",
        "~/x",
        "/home/",
        "/Users/",
        "/home/someone",
        "/drives/b!x/root:/Users/Team/Archive",
        "Permission denied: /home/***/exports/report.csv",
        '"C:\\\\Users\\\\***\\\\f"',
    ],
)
def test_not_flagged(text):
    assert not found(text)


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args], cwd=root, check=True,
                   capture_output=True)


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    write(tmp_path, LOGS, json.dumps({"tb": 'File "/home/someone/dev/c.py", line 1'}))
    write(tmp_path, REQUESTS, json.dumps({"url": "/home/someone/x/"}))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path


def local_path_exit(root, capsys, **kwargs):
    code = cc.run(root, **kwargs)
    out = capsys.readouterr().out
    assert "someone" not in out
    return code, out


def test_committed_file_passes(repo, capsys):
    assert local_path_exit(repo, capsys, folders=["ex-foo"])[0] == 0
    assert local_path_exit(repo, capsys, files=cc.changed_targets(repo, "origin/main"))[0] == 0


def test_changed_file_is_flagged(repo, capsys):
    write(repo, LOGS, json.dumps({"tb": 'File "/home/someone/dev/d.py", line 2'}))
    code, out = local_path_exit(repo, capsys, folders=["ex-foo"])
    assert code == 1 and f"{LOGS}:1: local-path" in out
    code, out = local_path_exit(repo, capsys, files=cc.changed_targets(repo, "origin/main"))
    assert code == 1 and f"{LOGS}:1: local-path" in out
    assert REQUESTS not in out


def test_new_untracked_file_is_flagged(repo, capsys):
    new = "components/ex-foo/tests/functional/02_fail/source/data/cassettes/logs.json"
    write(repo, new, json.dumps({"tb": "/Users/someone/a.py"}))
    code, out = local_path_exit(repo, capsys, folders=["ex-foo"])
    assert code == 1 and f"{new}:1: local-path" in out
    assert "tools/component record" in out


def test_own_directory_is_image_code(repo, capsys):
    """An image that copies the folder into /home/ shows its own code at /home/<top-level dir>/: not a user."""
    (repo / "components/ex-foo/foo_writer").mkdir()
    write(repo, LOGS, json.dumps({"tb": 'File "/home/foo_writer/app.py", line 3'}))
    assert local_path_exit(repo, capsys, folders=["ex-foo"])[0] == 0
    assert local_path_exit(repo, capsys, files=cc.changed_targets(repo, "origin/main"))[0] == 0
    write(repo, LOGS, json.dumps({"tb": 'File "/home/someone/foo_writer/app.py", line 3'}))
    assert local_path_exit(repo, capsys, folders=["ex-foo"])[0] == 1


@pytest.mark.parametrize("text", ['"/Users/foo_writer/a.py"', '"C:\\\\Users\\\\foo_writer\\\\a.py"'])
def test_own_directory_counts_only_under_home(text):
    assert list(cc.local_path_offsets(text, {"foo_writer"}))
    assert not list(cc.local_path_offsets('"/home/foo_writer/a.py"', {"foo_writer"}))
