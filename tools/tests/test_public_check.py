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


def test_hook_blocks_text_flags_body_files_and_heredocs(patterns, tmp_path):
    body = tmp_path / "body.md"
    body.write_text(f"Context: {MARKER}\n")
    blocked = [
        f'gh pr create --draft --title "x" --body "runs on the {MARKER} stack"',
        f"gh pr edit 12 --body-file {body}",
        f"gh issue comment 3 -F {body}",
        f"cd {tmp_path} && gh pr comment 1 --body-file body.md",  # relative to the folder after cd
        f'cd {tmp_path} && gh pr comment 1 --body "$(cat body.md)"',
        f'gh pr comment 1 -R https://github.com/keboola/components --body "{MARKER}"',
        f'gh pr merge 5 --squash --body "{MARKER}"',
        f'/usr/bin/gh pr close 5 --comment "{MARKER}"',
        f"gh pr create -t x -F - <<'EOF'\n{MARKER}\nEOF",
    ]
    for command in blocked:
        res = run_hook(command, patterns)
        assert res.returncode == 2, command
        assert MARKER not in res.stderr


def test_hook_fails_closed_on_text_it_cannot_read(patterns):
    assert run_hook("gh pr create -t x --body-file missing.md", patterns).returncode == 2
    assert run_hook("cat body.md | gh pr create -t x --body-file -", patterns).returncode == 2


def test_hook_lets_other_commands_paths_and_clean_text_pass(patterns, tmp_path):
    assert run_hook(f"grep -r {MARKER} components/", patterns).returncode == 0  # not a gh text command
    assert run_hook('gh pr create --title "Fix pagination" --body "No markers"', patterns).returncode == 0
    # paths are not text that reaches GitHub (worktree paths may name a private repository)
    clean = tmp_path / f"{MARKER}-wt"
    clean.mkdir()
    (clean / "body.md").write_text("Nothing internal\n")
    assert run_hook(f"cd {clean} && gh pr comment 1 --body-file {clean}/body.md", patterns).returncode == 0
    assert run_hook(f'gh pr comment 5 -R keboola/other-repo --body "{MARKER}"', patterns).returncode == 0


def test_hook_parses_only_the_gh_call_and_its_environment(patterns, tmp_path):
    # an apostrophe in a heredoc must not break parsing of the title
    assert run_hook(f"gh pr create --title \"Run on {MARKER} now\" --body-file - <<'EOF'\nDon't panic\nEOF", patterns).returncode == 2
    # words of other commands are not gh flags
    assert run_hook("grep -F foo x.txt; git checkout -b topic && gh pr comment 1 --body ok", patterns).returncode == 0
    # attached short flag values
    assert run_hook(f'gh pr comment 1 -b"{MARKER} here"', patterns).returncode == 2
    # shell variables in the text cannot be read: fail closed
    assert run_hook('gh pr comment 1 --body "$BODY"', patterns).returncode == 2
    # GH_REPO given in the command wins over the origin of a private folder
    private = tmp_path / "private"
    private.mkdir()
    subprocess.run(["git", "init", "-q", str(private)], check=True)
    subprocess.run(["git", "-C", str(private), "remote", "add", "origin", "git@github.com:keboola/other-repo.git"], check=True)
    assert run_hook(f'gh pr comment 1 --body "{MARKER}"', patterns, cwd=private).returncode == 0
    assert run_hook(f'GH_REPO=keboola/components gh pr comment 1 --body "{MARKER}"', patterns, cwd=private).returncode == 2
    assert run_hook(f'export GH_REPO=keboola/components; gh pr comment 1 --body "{MARKER}"', patterns, cwd=private).returncode == 2


def test_hook_shell_forms(patterns, tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    subprocess.run(["git", "init", "-q", str(private)], check=True)
    subprocess.run(["git", "-C", str(private), "remote", "add", "origin", "git@github.com:keboola/other-repo.git"], check=True)
    blocked = [
        f'gh pr create --draft \\\n  --title "Run on {MARKER}" \\\n  --body "x"',  # line continuation
        f'echo start; $(gh pr comment 1 --body "{MARKER}")',
        f'echo `gh pr comment 1 --body "{MARKER}"`',
        f"# note\ngh pr comment 1 --body \"{MARKER}\"",
        f"gh pr create -F - <<'EOF' --title \"{MARKER}\"\nok\nEOF",  # flags after the heredoc marker
        f'gh pr comment 1 --body "-Rkeboola/other-repo {MARKER}"',  # a value is never read as a flag
        f'gh pr review 5 -c -b "{MARKER}"',  # -c is a switch in pr review
        'gh pr comment 1 --body "$(cat /etc/hostname) $(whoami)"',  # an unreadable substitution
    ]
    for command in blocked:
        assert run_hook(command, patterns).returncode == 2, command
    # a GH_REPO that is not a prefix of the call makes the target unknown: scanned
    assert run_hook(f'GH_REPO=keboola/other-repo; gh pr comment 1 --body "{MARKER}"', patterns).returncode == 2
    assert run_hook(f'export GH_REPO=keboola/other-repo; gh pr comment 1 --body "{MARKER}"', patterns, cwd=private).returncode == 2
    passing = [
        "gh pr comment 1 --body 'Run `make test`, then check $PATH'",  # single quotes are literal
        'grep -n "gh pr create" scripts/ship-pr.sh',  # gh only inside quotes
        f"gh pr comment 1 --body \"$(cat <<'EOF'\nUse `x` and don't panic\nEOF\n)\"",
    ]
    for command in passing:
        assert run_hook(command, patterns).returncode == 0, command


def test_hook_unknown_targets_and_nested_shells(patterns, tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    subprocess.run(["git", "init", "-q", str(private)], check=True)
    subprocess.run(["git", "-C", str(private), "remote", "add", "origin", "git@github.com:keboola/other-repo.git"], check=True)
    for command in [
        f'GH_REPO=keboola/components; gh pr comment 1 --body "{MARKER}"',  # bare assignment updates an exported var
        f'unset GH_REPO; gh pr comment 1 --body "{MARKER}"',
        f'gh pr comment 1 -R "$REPO" --body "{MARKER}"',
        f'bash -c "gh pr comment 1 --body {MARKER}"',
        f"echo 1 | xargs -I{{}} gh pr comment {{}} --body {MARKER}",
    ]:
        assert run_hook(command, patterns, cwd=private).returncode == 2, command
    assert run_hook(f'git commit -m "docs: how gh pr create works"', patterns).returncode == 0


def test_hook_wrappers_cd_and_unquoted_heredocs(patterns, tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    subprocess.run(["git", "init", "-q", str(private)], check=True)
    subprocess.run(["git", "-C", str(private), "remote", "add", "origin", "git@github.com:keboola/other-repo.git"], check=True)
    assert run_hook(f'timeout 30 gh pr comment 1 --body "{MARKER}"', patterns).returncode == 2
    assert run_hook('timeout 30 gh pr comment 1 --body "clean"', patterns).returncode == 0
    assert run_hook(f'env GH_PAGER= gh pr comment 1 --body "{MARKER}"', patterns).returncode == 2
    # a cd (maybe in a subshell) makes the target unknown: scanned even from a private folder
    assert run_hook(f'(cd {private}) && gh pr comment 1 --body "{MARKER}"', patterns).returncode == 2
    # an unquoted heredoc expands $ and backticks: blocked
    assert run_hook("gh pr create -t x -F - <<EOF\nRun `make test`\nEOF", patterns).returncode == 2
    assert run_hook("gh pr create -t x -F - <<'EOF'\nRun `make test`\nEOF", patterns).returncode == 0


def test_hook_wrapper_and_nested_shell_forms(patterns, tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    subprocess.run(["git", "init", "-q", str(private)], check=True)
    subprocess.run(["git", "-C", str(private), "remote", "add", "origin", "git@github.com:keboola/other-repo.git"], check=True)
    for command in [
        f'env -C /tmp gh pr comment 1 --body "{MARKER}"',  # wrapper: target unknown, scanned from a private folder
        f'bash --norc -c "gh pr comment 1 --body {MARKER}"',
        f"ssh host 'gh pr comment 1 --body {MARKER}'",
        f"find . -name x -exec gh pr comment 1 --body {MARKER} +",
        f'true && builtin cd /tmp && gh pr comment 1 --body "{MARKER}"',
    ]:
        assert run_hook(command, patterns, cwd=private).returncode == 2, command


def test_hook_gh_call_in_a_segment_with_the_word_cd(patterns):
    assert run_hook(f'gh pr comment 1 --body "{MARKER}" cd', patterns).returncode == 2
    assert run_hook('gh pr comment 1 --body ok cd', patterns).returncode == 0  # parsed, not a false block


def test_hook_cd_argument_and_heredoc_targets(patterns, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "body.md").write_text("clean\n")
    (tmp_path / "body.md").write_text(f"{MARKER}\n")
    # cd as an argument of gh does not move the folder the body file resolves in
    assert run_hook(f"gh pr comment 1 --body-file body.md cd {other}", patterns, cwd=tmp_path).returncode == 2
    # a body file that does not exist yet is blocked, also when the same command writes it
    assert run_hook(f"cat > {tmp_path}/new.md <<'EOF'\nok\nEOF\ngh pr create -t x -F {tmp_path}/new.md", patterns).returncode == 2
    # a cd the hook does not model leaves the folder unknown: a relative body file is blocked
    assert run_hook(f"builtin cd {other} && gh pr comment 1 --body-file body.md", patterns, cwd=tmp_path).returncode == 2
    assert run_hook(f"cd -P {other} && gh pr comment 1 --body-file body.md", patterns, cwd=tmp_path).returncode == 2
    assert run_hook(f"cd {other} && gh pr comment 1 --body-file body.md", patterns, cwd=tmp_path).returncode == 0


def test_hook_takes_the_target_from_a_url_selector(patterns, tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    subprocess.run(["git", "init", "-q", str(private)], check=True)
    subprocess.run(["git", "-C", str(private), "remote", "add", "origin", "git@github.com:keboola/other-repo.git"], check=True)
    # a public PR named by URL from a private folder: gh posts to the public repo, so the text is scanned
    url = "https://github.com/keboola/components/pull/12"
    assert run_hook(f'gh pr comment {url} --body "{MARKER}"', patterns, cwd=private).returncode == 2
    assert run_hook(f'gh issue comment {url.replace("pull", "issues")} --body "{MARKER}"', patterns, cwd=private).returncode == 2
    # a private PR named by URL from a public folder is not scanned
    assert run_hook(f'gh pr comment https://github.com/keboola/other-repo/pull/3 --body "{MARKER}"', patterns).returncode == 0
    # a variable in the selector may name a public repository: scanned
    assert run_hook(f'gh pr comment https://github.com/keboola/$repo/pull/1 --body "{MARKER}"', patterns, cwd=private).returncode == 2
    assert run_hook(f'gh pr comment "$PR_URL" --body "{MARKER}"', patterns, cwd=private).returncode == 2
    assert run_hook('gh pr comment "$PR_URL" --body "clean"', patterns, cwd=private).returncode == 0
    # a release tag in a variable cannot change the repository: a private release is not scanned
    assert run_hook('gh release edit "$TAG" --notes "$NOTES"', patterns, cwd=private).returncode == 0
    # an explicit -R wins over a selector with a variable
    assert run_hook(f'gh pr comment "$N" -R keboola/other-repo --body "{MARKER}"', patterns).returncode == 0
    # a URL inside the text is not a selector
    assert run_hook(f'gh pr comment 1 --body "see https://github.com/keboola/other-repo/pull/3 {MARKER}"', patterns).returncode == 2


def test_hook_reads_review_comments_and_skips_shell_comments(patterns):
    # --comment is a switch of `gh pr review`, not a flag that takes the next word as its text
    assert run_hook(f'gh pr review 5 --comment --body "{MARKER}"', patterns).returncode == 2
    # an apostrophe in a shell comment opens no quote: it neither hides the text nor blocks a clean one
    assert run_hook(f'# don\'t wait\ngh pr comment 5 --body "{MARKER}"\n# it\'s done', patterns).returncode == 2
    assert run_hook('# don\'t wait\ngh pr comment 5 --body "clean"', patterns).returncode == 0
    # a backslash at the end of a comment does not continue it, `#` inside a word starts no comment
    assert run_hook(f'# note \\\ngh pr comment 5 --body "{MARKER}"', patterns).returncode == 2
    assert run_hook(f'gh pr comment 5#x --body "{MARKER}"', patterns).returncode == 2
    assert run_hook(f"gh pr comment 5 --body a\u00a0#{MARKER}", patterns).returncode == 2  # no word break in bash


def test_hook_reads_gh_calls_in_loops_and_next_to_shell_names_in_flags(patterns):
    for text, code in (("clean", 0), (MARKER, 2)):
        assert run_hook(f'for n in 1 2; do gh pr comment $n -R keboola/components --body "{text}"; done', patterns).returncode == code
        assert run_hook(f'gh pr edit 1 --body "{text}" && gh pr checks 1 --watch', patterns).returncode == code
    for shell in ("bash", "/bin/sh", "bash.exe"):
        assert run_hook(f"{shell} -c 'gh pr comment 1 --body {MARKER}'", patterns).returncode == 2


def test_hook_command_warns_and_lets_bash_pass_when_the_hook_file_is_missing(tmp_path):
    # python3 exits 2 on a missing script and exit 2 blocks the tool, so without the guard every Bash call fails
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
    command = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path)}
    res = subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True, env=env)
    assert res.returncode == 0
    assert "not checked" in json.loads(res.stdout)["systemMessage"]
