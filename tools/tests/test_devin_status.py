"""Tests of scripts/devin-status.sh: which `Devin Review` statuses on the head commit count and what the script
says. The script runs for real; `gh` is a stand-in on PATH that answers from a scenario. The statuses are given as
GitHub lists them (`GET /repos/{owner}/{repo}/commits/{ref}/statuses`): every state change is its own entry with
its creator, newest first, and `gh api --paginate --jq` filters every page on its own.
Run: uvx pytest tools/tests
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
DEVIN = 158243242
SOMEONE_ELSE = 999

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, subprocess, sys

args = sys.argv[1:]
scenario = json.load(open(os.environ["FAKE_GH_SCENARIO"]))
line = " ".join(args)
if args[:2] == ["pr", "view"]:
    print("0" * 40)
elif "/statuses" in line:
    if scenario["api_fails"]:
        print("gh: Resource not accessible by integration (HTTP 403)", file=sys.stderr)
        sys.exit(1)
    # as gh does with --paginate and --jq: the filter runs on every page on its own
    expr = args[args.index("--jq") + 1]
    for page in scenario["pages"]:
        done = subprocess.run(["jq", "-r", expr], input=json.dumps(page), text=True)
        if done.returncode:
            sys.exit(done.returncode)
elif "graphql" in line:
    print("")
'''


def status(state, description, minutes_ago, creator=DEVIN, context="Devin Review"):
    at = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return {"context": context, "state": state, "description": description,
            "created_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "creator": {"id": creator}}


def run(tmp_path, *pages, api_fails=False):
    """Runs the script on PR 5 of a repository where Devin Review runs; returns (exit code, stdout)."""
    bin_dir, repo = tmp_path / "bin", tmp_path / "repo"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH.replace("#!/usr/bin/env python3", f"#!{sys.executable}"))
    gh.chmod(0o755)
    (tmp_path / "scenario.json").write_text(json.dumps({"pages": list(pages), "api_fails": api_fails}))
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "GH_REPO": "acme/kit",
           "SHIP_DEVIN_REPOS": "acme/kit", "FAKE_GH_SCENARIO": str(tmp_path / "scenario.json")}
    done = subprocess.run(["bash", str(SCRIPTS / "devin-status.sh"), "5"], cwd=repo, env=env, capture_output=True,
                          text=True, timeout=60)
    return done.returncode, done.stdout


@pytest.mark.parametrize("statuses, verdict", [
    ([status("success", "No issues found", 10), status("pending", "Analyzing", 15)], "DONE:"),
    ([status("pending", "Analyzing", 3)], "WAIT:"),
    ([status("success", "No issues found", 1), status("pending", "Analyzing", 5)], "WAIT:"),
    ([status("pending", "Analyzing", 1), status("success", "No issues found", 9)], "WAIT:"),
    ([status("success", "Full review skipped: auto-review spend limit reached", 10)], "HUMAN:"),
    ([status("failure", "Review skipped: merge conflict", 10)], "ACT:"),
    ([status("pending", "Analyzing", 20)], "HUMAN:"),
], ids=["finished", "analysing", "finished under 2 min ago", "analysing again after a success", "spend limit",
        "merge conflict", "analysing for 20 min"])
def test_the_newest_status_of_devin_decides(tmp_path, statuses, verdict):
    code, out = run(tmp_path, statuses)
    assert code == 0
    assert out.startswith(verdict), out


@pytest.mark.parametrize("statuses", [
    [status("success", "No issues found", 10, creator=SOMEONE_ELSE)],
    [status("success", "No issues found", 1, creator=SOMEONE_ELSE), status("pending", "Analyzing", 4)],
], ids=["only another account", "another account over Devin's pending"])
def test_a_status_of_another_account_does_not_count(tmp_path, statuses):
    code, out = run(tmp_path, statuses)
    assert code == 0
    assert out.startswith("WAIT:"), out


def test_every_page_of_the_statuses_is_read(tmp_path):
    code, out = run(tmp_path, [status("success", "ok", 5, creator=1, context="other")],
                    [status("success", "No issues found", 10), status("pending", "Analyzing", 12)])
    assert code == 0
    assert out.startswith("DONE:"), out


def test_an_api_error_stops_the_script(tmp_path):
    code, out = run(tmp_path, api_fails=True)
    assert code != 0
    assert not out.startswith(("DONE", "WAIT")), out
