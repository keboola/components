"""Tests of tools/public-check --text and the hook .claude/hooks/public-text-check.py. Run: uvx pytest tools/tests

The marker is made up at run time (no real internal name in this public file).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "tools" / "public-check"
HOOK = ROOT / ".claude" / "hooks" / "public-text-check.py"
MARKER = "zq" + "xmarkercorp"


@pytest.fixture
def patterns(tmp_path):
    path = tmp_path / "patterns.txt"
    path.write_text(f"# test markers\ncustomer {MARKER}\n")
    return path


def run_check(text, patterns, *args):
    env = {**os.environ, "PUBLIC_CHECK_PATTERNS": str(patterns) if patterns else ""}
    return subprocess.run([sys.executable, str(CHECK), *args], input=text, capture_output=True, text=True, env=env)


def run_hook(command, patterns, cwd=ROOT):
    env = {**os.environ, "PUBLIC_CHECK_PATTERNS": str(patterns), "CLAUDE_PROJECT_DIR": str(ROOT)}
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, env=env)


def test_text_hit_prints_only_the_category(patterns):
    res = run_check(f"Title\nThe stack of {MARKER.upper()} is slow\n", patterns, "--text", "-")
    assert res.returncode == 1
    assert "text:2: customer" in res.stdout
    assert MARKER not in (res.stdout + res.stderr).lower()


def test_text_clean_and_without_patterns(patterns, tmp_path):
    assert run_check("Title\nNothing internal here\n", patterns, "--text", "-").returncode == 0
    body = tmp_path / "body.md"
    body.write_text(f"see {MARKER}\n")
    assert run_check("", patterns, "--text", str(body)).returncode == 1
    assert run_check(f"see {MARKER}\n", None, "--text", "-").returncode == 0  # no patterns: skipped


def test_hook_blocks_body_and_body_file(patterns, tmp_path):
    res = run_hook(f'gh pr create --draft --title "x" --body "runs on the {MARKER} stack"', patterns)
    assert res.returncode == 2
    assert "customer" in res.stderr and MARKER not in res.stderr
    body = tmp_path / "body.md"
    body.write_text(f"Context: {MARKER}\n")
    assert run_hook(f"gh pr edit 12 --body-file {body}", patterns).returncode == 2
    assert run_hook(f"gh issue comment 3 -F {body}", patterns).returncode == 2


def test_hook_lets_other_commands_and_clean_text_pass(patterns):
    assert run_hook(f"grep -r {MARKER} components/", patterns).returncode == 0  # not a gh text command
    assert run_hook('gh pr create --title "Fix pagination" --body "No markers"', patterns).returncode == 0
    assert run_hook(f'gh pr comment 5 -R keboola/other-repo --body "{MARKER}"', patterns).returncode == 0
