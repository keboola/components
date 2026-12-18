"""Tests of what scripts/merge-pr.sh leaves behind after a merge, with and without SHIP_KEEP_WORKTREE. The script and
git run for real in a throwaway repository with a linked worktree; `gh` is a stand-in that answers for a PR that is
approved and merged. Its `pr merge --delete-branch` removes the remote branch, the local worktree and the local
branch, as gh does.
Run: uvx pytest tools/tests
"""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "merge-pr.sh"

FAKE_GH = r"""#!/usr/bin/env bash
echo "$*" >> "$FAKE_GH_LOG"
case "$*" in
  "pr view"*isDraft*) echo false ;;
  "pr view"*reviewDecision*) printf 'APPROVED\tfalse\n' ;;
  "pr view"*mergeable*) echo MERGEABLE ;;
  "pr view"*headRefName*) echo feature ;;
  "pr view"*baseRefName*) echo main ;;
  "pr view"*"--json state "*) echo MERGED ;;
  "pr view"*"--json id "*) echo PR_1 ;;
  "pr checks"*) echo "ci-ok pass" ;;
  "api"*required_status_checks*) printf '1\nci-ok\n' ;;
  "api"*merge_queue*) echo "$FAKE_QUEUE" ;;
  "pr merge"*--delete-branch*)
    git -C "$FAKE_MAIN" push -q origin --delete feature
    git -C "$FAKE_MAIN" worktree remove --force "$FAKE_WT"
    git -C "$FAKE_MAIN" branch -q -D feature ;;
esac
"""


def git(cwd, *args):
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                          capture_output=True, text=True)
    return done.stdout.strip()


@pytest.fixture
def merge(tmp_path):
    """Returns merge(queue, keep) -> (the finished run from inside the worktree, main checkout, worktree)."""
    main, wt, gh = tmp_path / "main", tmp_path / "wt", tmp_path / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    git(tmp_path, "init", "-q", "--bare", "origin.git")
    git(tmp_path, "init", "-q", "-b", "main", str(main))
    (main / ".gitignore").write_text(".scratch/\n")
    git(main, "add", ".gitignore")
    git(main, "commit", "-q", "-m", "init")
    git(main, "remote", "add", "origin", str(tmp_path / "origin.git"))
    git(main, "worktree", "add", "-q", "-b", "feature", str(wt))
    git(main, "push", "-q", "origin", "main", "feature")
    (wt / ".scratch").mkdir()
    (wt / ".scratch" / "notes.md").write_text("notes\n")

    def run(queue, keep):
        env = {k: v for k, v in os.environ.items() if not k.startswith("SHIP_")}
        env.update(PATH=f"{gh.parent}{os.pathsep}{env['PATH']}", GH_REPO="acme/kit", FAKE_QUEUE=queue,
                   FAKE_MAIN=str(main), FAKE_WT=str(wt), FAKE_GH_LOG=str(tmp_path / "gh.log"))
        if keep is not None:
            env["SHIP_KEEP_WORKTREE"] = keep
        done = subprocess.run(["bash", str(SCRIPT), "5", str(wt)], cwd=wt, env=env, capture_output=True, text=True,
                              timeout=60)
        return done, main, wt

    return run


QUEUE = pytest.mark.parametrize("queue", ["true", "false"], ids=["merge queue", "direct squash merge"])


@QUEUE
@pytest.mark.parametrize("keep", ["1", "true"])
def test_setting_leaves_the_worktree_and_the_local_branch(merge, queue, keep):
    done, main, wt = merge(queue, keep)
    assert done.returncode == 0, done.stderr
    assert (wt / ".scratch" / "notes.md").read_text() == "notes\n"
    assert git(wt, "branch", "--show-current") == "feature"
    assert git(main, "ls-remote", "--heads", "origin", "feature") == ""
    assert f"left the worktree {wt} and the local branch feature" in done.stdout
    assert "getcwd" not in done.stderr


@QUEUE
@pytest.mark.parametrize("keep", [None, "", "0"], ids=["unset", "empty", "0"])
def test_without_the_setting_both_are_removed(merge, queue, keep):
    done, main, wt = merge(queue, keep)
    assert done.returncode == 0, done.stderr
    assert not wt.exists()
    assert git(main, "branch", "--list", "feature") == ""
    assert git(main, "ls-remote", "--heads", "origin", "feature") == ""
