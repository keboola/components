"""Tests of scripts/ready-pr.sh and scripts/merge-pr.sh on a PR whose head commit CI never started on
(ship_ci_not_started in scripts/ship.config.sh). The scripts run for real; `gh` is a stand-in on PATH that answers
from a scenario and logs every call. The stand-in gives the two messages of `gh pr checks` (exit 1) as gh does:
"no checks reported" when nothing reported on the commit (gh source, pkg/cmd/pr/checks/checks.go) and "no required
checks reported" when only other checks did (read from gh 2.100.0 on a real PR on 2026-12-08).
Run: uvx pytest tools/tests
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, subprocess, sys

args = sys.argv[1:]
scenario = json.load(open(os.environ["FAKE_GH_SCENARIO"]))
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(" ".join(args).replace("\n", " ") + "\n")


def answer(data):
    text = json.dumps(data)
    if "--jq" in args:
        expr = args[args.index("--jq") + 1]
        sys.exit(subprocess.run(["jq", "-r", expr], input=text, text=True).returncode)
    print(text)
    sys.exit(0)


line = " ".join(args)
if args[:2] == ["pr", "view"]:
    answer({
        "state": scenario["state"], "isDraft": scenario["draft"], "headRefOid": "0" * 40,
        "author": {"login": "dev"}, "statusCheckRollup": scenario["checks"], "baseRefName": "main",
        "headRefName": "feature", "mergeable": "MERGEABLE", "reviewDecision": "APPROVED",
        "autoMergeRequest": None, "id": "PR_1",
    })
if args[:2] == ["pr", "checks"]:
    if not scenario["checks"]:
        print("no checks reported on the 'feature' branch", file=sys.stderr)
        sys.exit(1)
    if "--required" in args and not scenario["required_reported"]:
        print("no required checks reported on the 'feature' branch", file=sys.stderr)
        sys.exit(1)
    print("some-check\tpass\t3s\thttps://example.test/run")
    sys.exit(0)
if args[0] == "api":
    if "rules/branches/" in line:
        rules = [{"type": "merge_queue"}]
        if scenario["required"]:
            contexts = [{"context": name} for name in scenario["required"]]
            rules.append({"type": "required_status_checks", "parameters": {"required_status_checks": contexts}})
        answer(rules)
    if "requested_reviewers" in line:
        answer({"users": [], "teams": []})
    if "enqueuePullRequest" in line:
        if scenario["enqueue_fails"]:
            print("Required status check is expected", file=sys.stderr)
            sys.exit(1)
        answer({"data": {"enqueuePullRequest": {"mergeQueueEntry": {"position": 1}}}})
    if "graphql" in line:
        answer({"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": []}}}}})
    answer([])
sys.exit(0)
'''

FINISHED_OTHER_CHECK = {"__typename": "StatusContext", "context": "Devin Review", "state": "SUCCESS"}
RUNNING_CI_JOB = {"__typename": "CheckRun", "name": "ci / plan", "status": "IN_PROGRESS", "conclusion": ""}
FINISHED_REQUIRED = {"__typename": "CheckRun", "name": "ci-ok", "status": "COMPLETED", "conclusion": "SUCCESS"}


def run(tmp_path, script, **scenario):
    """Runs the script on PR 5 in a throwaway repository; returns (exit code, stderr, the gh calls)."""
    scenario = {"state": "OPEN", "draft": True, "checks": [], "required_reported": False, "required": ["ci-ok"],
                "enqueue_fails": False, **scenario}
    bin_dir, repo, log = tmp_path / "bin", tmp_path / "repo", tmp_path / "gh.log"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH.replace("#!/usr/bin/env python3", f"#!{sys.executable}"))
    gh.chmod(0o755)
    # merge-pr.sh waits up to an hour for the merge queue: without the wait a run that goes too far fails fast
    sleep = bin_dir / "sleep"
    sleep.write_text("#!/bin/sh\nexit 0\n")
    sleep.chmod(0o755)
    (tmp_path / "scenario.json").write_text(json.dumps(scenario))
    log.write_text("")
    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "origin.git")], check=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(tmp_path / "origin.git")], check=True)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "GH_REPO": "acme/kit",
           "FAKE_GH_SCENARIO": str(tmp_path / "scenario.json"), "FAKE_GH_LOG": str(log)}
    done = subprocess.run(["bash", str(SCRIPTS / script), "5"], cwd=repo, env=env, capture_output=True, text=True,
                          timeout=300)
    return done.returncode, done.stderr, log.read_text().splitlines()


NO_CI = pytest.mark.parametrize("checks", [[FINISHED_OTHER_CHECK], []],
                                ids=["only another check reported", "no check at all"])


@NO_CI
def test_ready_pr_keeps_the_draft_when_ci_never_started(tmp_path, checks):
    code, err, calls = run(tmp_path, "ready-pr.sh", checks=checks)
    assert code == 1
    assert "CI did not start" in err and "gh pr close 5 && gh pr reopen 5" in err
    assert "pr ready 5" not in calls


@pytest.mark.parametrize("scenario", [
    {"checks": [FINISHED_REQUIRED], "required_reported": True},
    {"checks": [FINISHED_OTHER_CHECK, RUNNING_CI_JOB]},
    {"checks": [FINISHED_OTHER_CHECK], "required": []},
    {"checks": [FINISHED_REQUIRED], "required_reported": True, "required": ["Lint, format"]},
], ids=["required check reported", "CI still running", "branch requires no check",
        "one check with a comma in its name"])
def test_ready_pr_marks_the_pr_ready(tmp_path, scenario):
    code, err, calls = run(tmp_path, "ready-pr.sh", **scenario)
    assert code == 0, err
    assert "pr ready 5" in calls


@pytest.mark.parametrize("script", ["ready-pr.sh", "merge-pr.sh"])
def test_a_second_required_check_stops_both_scripts(tmp_path, script):
    code, err, calls = run(tmp_path, script, draft=script == "ready-pr.sh", checks=[FINISHED_REQUIRED],
                           required_reported=True, required=["ci-ok", "lint"])
    assert code == 1
    assert "more than one status check (ci-ok, lint)" in err and "one-required-check" in err
    assert not [c for c in calls if c.startswith(("pr ready", "pr merge")) or "enqueuePullRequest" in c]


@NO_CI
def test_merge_pr_stops_without_auto_merge_when_ci_never_started(tmp_path, checks):
    code, err, calls = run(tmp_path, "merge-pr.sh", draft=False, checks=checks, enqueue_fails=True)
    assert code == 1
    assert "CI did not start" in err and "auto-merge not turned on" in err
    assert not [c for c in calls if "enqueuePullRequest" in c or c.startswith("pr merge")]


def test_merge_pr_still_falls_back_to_gh_pr_merge_when_the_required_check_ran(tmp_path):
    code, err, calls = run(tmp_path, "merge-pr.sh", state="MERGED", draft=False, checks=[FINISHED_REQUIRED],
                           required_reported=True, enqueue_fails=True)
    assert code == 0, err
    assert "pr merge 5" in calls
