#!/usr/bin/env python3
"""PreToolUse hook: check text that gh sends to a public repository for internal markers.

tools/public-check scans the files of a branch; a PR title and body, a comment or release notes go to GitHub straight
from the command line and were never scanned (a PR body once named single-tenant stacks). This hook finds gh commands
that send text (`gh pr|issue create|new|edit|comment|review|merge|close`, `gh release create|edit`) and runs
`tools/public-check --text -` on what they send: the values of the text flags, any heredoc body in the Bash command
and the files passed with --body-file/-F/--notes-file. Like public-check, it prints only the category, never the match.

It scans only when the target repository is public (SHIP_PUBLIC_REPOS in scripts/ship.config.sh): -R/--repo, else
GH_REPO, else the origin of the folder the command runs in. Paths and other words of the command are not scanned (a
worktree path may name a private repository). Without patterns (PUBLIC_CHECK_PATTERNS, or the repository that holds
this kit as public/) the command passes, as public-check does.
Fails closed: a body file it cannot read, `--body-file -` without a heredoc, `$(cat <file>)` it cannot read, or a
public-check error blocks the command. Known gap: `gh api` calls that post text.
"""
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GH_TEXT = re.compile(
    r"(?:^|[\s;&|(`'\"/])gh\s+(?:(?:pr|issue)\s+(?:create|new|edit|comment|review|merge|close)|release\s+(?:create|edit))\b"
)
TEXT_FLAGS = ["-t", "--title", "-b", "--body", "--subject", "-c", "--comment", "-n", "--notes"]
FILE_FLAGS = ["-F", "--body-file", "--notes-file"]
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)\n\s*\1\s*(?:\n|$)", re.DOTALL)
CAT_FILE = re.compile(r"\$\(\s*cat\s+([^\s<)][^\s)]*)\s*\)")
CD = re.compile(r"(?:^|[;&|(]\s*)cd\s+(\S+)")
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
# Shell expansions this hook cannot resolve; `$(cat <file>)` and `$(cat <<EOF ...)` are read instead.
EXPANSION = re.compile(r"\$\{?[A-Za-z_]|`|\$\((?!\s*cat\b)")


def block(reason):
    print(
        f"Blocked by public-text-check: {reason}. This repository is public: customer, stack, host, channel and "
        "private repository names must not reach GitHub. If the block is wrong, ask a maintainer to adjust the "
        "patterns.",
        file=sys.stderr,
    )
    return 2


def normalize_repo(value):
    value = value.strip().lower().rstrip("/")
    value = re.sub(r"^(https?://|ssh://)?(git@)?(www\.)?github\.com[:/]", "", value)
    return re.sub(r"\.git$", "", value)


def option_values(words, names):
    values = []
    for i, w in enumerate(words):
        for name in names:
            if w == name and i + 1 < len(words):
                values.append(words[i + 1])
            elif not name.startswith("--") and w.startswith(name) and len(w) > len(name) and not w.startswith("--"):
                values.append(w[len(name) :].removeprefix("="))  # attached short form: -bTEXT, -Rowner/repo
            elif name.startswith("--") and w.startswith(name + "="):
                values.append(w.split("=", 1)[1])
    return values


def ship_settings():
    """PUBLIC_CHECK_PATTERNS and SHIP_PUBLIC_REPOS as scripts/ship.config.sh resolves them."""
    res = subprocess.run(
        ["bash", "-c", 'source scripts/ship.config.sh >/dev/null 2>&1; '
         'printf "%s\\n%s" "${PUBLIC_CHECK_PATTERNS:-}" "${SHIP_PUBLIC_REPOS:-}"'],
        cwd=ROOT, capture_output=True, text=True,
    )
    patterns, _, repos = res.stdout.partition("\n")
    return os.environ.get("PUBLIC_CHECK_PATTERNS") or patterns.strip(), {normalize_repo(r) for r in repos.split()}


def run_dir(cwd, command):
    """The folder gh runs in: the hook's cwd, moved by the last plain `cd <dir>` before gh."""
    head = command[: GH_TEXT.search(command).start()]
    folder = Path(cwd)
    for target in CD.findall(head):
        folder = folder / os.path.expanduser(target.strip("'\""))
    return folder


def gh_calls(command):
    """The words of each gh text command, with the NAME=value words in front of it. Heredoc bodies are cut out first
    (they are scanned whole; an apostrophe in one would break shell parsing). Raises ValueError when it cannot parse."""
    shell = HEREDOC.sub(" ", command).replace("\n", " ; ")
    lexer = shlex.shlex(shell, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    segments, current = [], []
    for token in lexer:
        if token and set(token) <= set(";&|"):
            segments.append(current)
            current = []
        else:
            current.append(token)
    segments.append(current)
    calls, shell_env = [], {}
    for words in segments:
        assignments = [x for x in words if ASSIGNMENT.match(x)]
        if words and (words[0] == "export" or len(assignments) == len(words)):  # `export X=1`, `X=1` for later calls
            shell_env.update(x.split("=", 1) for x in assignments)
            continue
        for i, w in enumerate(words):
            if (w == "gh" or w.endswith("/gh")) and GH_TEXT.search(" ".join(["", "gh", *words[i + 1 : i + 3]])):
                env = {**shell_env, **dict(x.split("=", 1) for x in words[:i] if ASSIGNMENT.match(x))}
                calls.append((env, words[i:]))
                break
    return calls


def target_repo(env, words, folder):
    repos = option_values(words, ["-R", "--repo"])
    if repos:
        return normalize_repo(repos[-1])
    if env.get("GH_REPO") or os.environ.get("GH_REPO"):
        return normalize_repo(env.get("GH_REPO") or os.environ["GH_REPO"])
    res = subprocess.run(["git", "-C", str(folder), "remote", "get-url", "origin"], capture_output=True, text=True)
    return normalize_repo(res.stdout) if res.returncode == 0 and res.stdout.strip() else None


def main():
    payload = json.load(sys.stdin)
    if payload.get("tool_name") != "Bash":
        return 0
    command = (payload.get("tool_input") or {}).get("command", "")
    if not GH_TEXT.search(command):
        return 0
    patterns, public_repos = ship_settings()
    if not patterns or not Path(patterns).is_file():
        return 0
    try:
        calls = gh_calls(command)
    except ValueError:
        return block("cannot parse the command to find the text gh sends; put the text in a --body-file")
    folder = run_dir(payload.get("cwd") or os.getcwd(), command)
    # Only the calls to a public repository, or to one this hook cannot tell, are scanned (all of them when the list of
    # public repositories did not resolve).
    words = [
        w for env, call in calls
        if not public_repos or (t := target_repo(env, call, folder)) is None or t in public_repos
        for w in call
    ]
    if not words:
        return 0

    heredocs = [body for _, body in HEREDOC.findall(command)]
    text = [*option_values(words, TEXT_FLAGS), *heredocs]
    for value in option_values(words, TEXT_FLAGS):
        if EXPANSION.search(value):
            return block("the text uses a shell variable or command substitution this hook cannot read; write the "
                         "text into a file and pass it with --body-file <absolute path>")
        for name in CAT_FILE.findall(value):
            path = folder / os.path.expanduser(name.strip("'\""))
            if not path.is_file():
                return block(f"cannot read `{name}` from `$(cat ...)` to check it; pass the text inline or with "
                             "--body-file <absolute path>")
            text.append(path.read_text(errors="replace"))
    for name in option_values(words, FILE_FLAGS):
        if name == "-":
            if not heredocs:
                return block("the body comes from stdin, which this hook cannot read; use --body-file <file> or a "
                             "heredoc in the same command")
            continue
        path = folder / os.path.expanduser(name)
        if path.is_file():
            text.append(path.read_text(errors="replace"))
        elif not heredocs:  # a heredoc in the same command may write the file; its body is scanned above
            return block(f"cannot read the body file `{name}` to check it; use an absolute path")

    res = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "public-check"), "--text", "-"],
        input="\n".join(text), capture_output=True, text=True, cwd=ROOT,
        env={**os.environ, "PUBLIC_CHECK_PATTERNS": patterns},
    )
    if res.returncode == 1:
        hits = sorted({line.split(": ", 1)[-1] for line in res.stdout.splitlines() if line.startswith("text:")})
        return block(f"the text this gh command sends contains an internal marker (categories: {', '.join(hits)}); "
                     "remove it and run the command again")
    if res.returncode != 0:
        return block(f"tools/public-check failed with exit code {res.returncode}, so the text was not checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
