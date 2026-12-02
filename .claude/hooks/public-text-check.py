#!/usr/bin/env python3
"""PreToolUse hook: check the text of a PR, issue or comment for internal markers before gh sends it to GitHub.

tools/public-check scans the files of a branch; a PR title and body or a comment goes to GitHub straight from the
command line and was never scanned (a PR body once named single-tenant stacks). This hook runs
`tools/public-check --text -` on the command of `gh pr|issue create|edit|comment` and `gh pr review` plus any file
it passes with --body-file/-F, and blocks the command on a hit. Like public-check, it prints only the category.

Patterns come from PUBLIC_CHECK_PATTERNS or, as in scripts/ship.config.sh, from the repository that holds this kit
as public/. Without patterns, or with -R/--repo naming another repository, the command passes.
Known gap: `gh api` calls that post text.
"""
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

GH_TEXT = re.compile(r"(?:^|[\s;&|(`])gh\s+(?:pr\s+(?:create|edit|comment|review)|issue\s+(?:create|edit|comment))\b")
ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def option_values(words, names):
    values = []
    for i, w in enumerate(words):
        for name in names:
            if w == name and i + 1 < len(words):
                values.append(words[i + 1])
            elif name.startswith("--") and w.startswith(name + "="):
                values.append(w.split("=", 1)[1])
    return values


def own_repo(cwd):
    res = subprocess.run(["git", "-C", cwd, "remote", "get-url", "origin"], capture_output=True, text=True)
    return re.sub(r"^(https://github\.com/|git@github\.com:)|\.git$", "", res.stdout.strip())


def patterns_file(cwd):
    if os.environ.get("PUBLIC_CHECK_PATTERNS"):
        return os.environ["PUBLIC_CHECK_PATTERNS"]
    res = subprocess.run(
        ["bash", "-c", 'source scripts/ship.config.sh >/dev/null 2>&1; printf %s "${PUBLIC_CHECK_PATTERNS:-}"'],
        cwd=ROOT, capture_output=True, text=True,
    )
    return res.stdout.strip()


def main():
    payload = json.load(sys.stdin)
    if payload.get("tool_name") != "Bash":
        return 0
    command = (payload.get("tool_input") or {}).get("command", "")
    if not GH_TEXT.search(command):
        return 0
    cwd = payload.get("cwd") or str(ROOT)
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    repos = option_values(words, ["-R", "--repo"])
    if repos and any(r != own_repo(cwd) for r in repos):
        return 0
    patterns = patterns_file(cwd)
    if not patterns or not Path(patterns).is_file():
        return 0

    text = [command]
    for name in option_values(words, ["-F", "--body-file"]):
        path = Path(cwd, name)
        if name != "-" and path.is_file():
            text.append(path.read_text(errors="replace"))
    res = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "public-check"), "--text", "-"],
        input="\n".join(text), capture_output=True, text=True, cwd=ROOT,
        env={**os.environ, "PUBLIC_CHECK_PATTERNS": patterns},
    )
    if res.returncode == 1:
        hits = [line for line in res.stdout.splitlines() if line.startswith("text:")]
        print(
            "Blocked by public-text-check: this PR/issue text or comment contains an internal marker "
            f"(categories: {', '.join(sorted({h.split(': ', 1)[-1] for h in hits}))}). This repository is public: "
            "remove customer, stack, host, channel and private repo names from the title, body and comment, then run "
            "the command again. If the marker is a false positive, ask a maintainer to adjust the patterns.",
            file=sys.stderr,
        )
        return 2
    if res.returncode != 0:
        print(f"public-text-check: public-check failed ({res.returncode}), command not checked", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
