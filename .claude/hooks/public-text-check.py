#!/usr/bin/env python3
"""PreToolUse hook: check text that gh sends to a public repository for internal markers.

tools/public-check scans the files of a branch; a PR title and body, a comment or release notes go to GitHub straight
from the command line and were never scanned (a PR body once named single-tenant stacks). This hook finds gh commands
that send text (`gh pr|issue create|new|edit|comment|review|merge|close`, `gh release create|edit`) and runs
`tools/public-check --text -` on what they send: the values of the text flags, the heredoc bodies of the Bash command
and the files passed with --body-file/-F/--notes-file. Like public-check, it prints only the category, never the match.

It scans a gh call unless its target is known and not public: a PR or issue URL given as the selector, else -R/--repo,
else a `GH_REPO=` prefix of that call, else the origin of the folder the call runs in (a PR or issue selector with
a variable makes it unknown); a GH_REPO set anywhere else in the command makes the target unknown. Public
repositories are SHIP_PUBLIC_REPOS in scripts/ship.config.sh. Paths and other words are not scanned (a worktree path
may name a private repository). Without patterns (PUBLIC_CHECK_PATTERNS, or the repository that holds this kit as
public/) the command passes, as public-check does.

It is a guard against slips, so when in doubt it blocks: a command that mentions a gh text call it cannot parse, a body
file it cannot read, `--body-file -` without a heredoc, a shell variable or substitution in the text (single-quoted
text is literal), an unquoted heredoc with `$` or backticks, gh inside `sh -c`, `eval` or `xargs`, or a public-check
error. A `cd` in the command makes the target unknown (subshells), so the text is scanned.
Known gaps, accepted for a guard against slips: `gh api` calls that post text, grouped short flags (`-db`), a `<<`
inside quotes, `<<-` terminators indented with tabs, -R/--repo before the subcommand (`gh -R x pr comment`), a
`--body-file -` fed by a pipe when the command also has an unrelated heredoc, a marker split across a `$(cat file)`
boundary, a gh default repository (`gh repo set-default`, an upstream remote) that differs from origin,
a gh call inside a heredoc that feeds a shell or an interpreter (`bash <<'EOF'`), a relative body file
after a `cd` that is conditional or runs in a loop.
"""
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GH_TEXT = re.compile(r"\bgh\s+(?:(?:pr|issue)\s+(?:create|new|edit|comment|review|merge|close)|release\s+(?:create|edit))\b")
SUBCOMMANDS = {"pr": {"create", "new", "edit", "comment", "review", "merge", "close"}, "issue": {"create", "new", "edit", "comment", "close"}, "release": {"create", "edit"}}
TEXT_FLAGS = {"-t", "--title", "-b", "--body", "--subject", "-c", "--comment", "-n", "--notes"}
FILE_FLAGS = {"-F", "--body-file", "--notes-file"}
REPO_FLAGS = {"-R", "--repo"}
SELECTOR_URL = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([^/\s]+/[^/\s]+)/(?:pull|issues)/\d+", re.IGNORECASE)
# gh flags of these subcommands that take a value; their value is never read as a flag
VALUE_FLAGS = TEXT_FLAGS | FILE_FLAGS | REPO_FLAGS | {
    "-B", "--base", "-H", "--head", "-a", "--assignee", "-l", "--label", "-m", "--milestone", "-p", "--project",
    "-r", "--reviewer", "-T", "--template", "--add-label", "--remove-label", "--add-assignee", "--remove-assignee",
    "--add-reviewer", "--remove-reviewer", "--add-project", "--remove-project", "--match-head-commit", "--author-email",
    "--target", "--discussion-category", "--notes-start-tag", "--recover", "--reason", "-A",
}
# flags that are switches (take no value) in some subcommands
SWITCHES = {("pr", "review"): {"-a", "-c", "--comment", "-r"}, ("pr", "merge"): {"-m", "-r", "-s", "-d"}, ("release", "create"): {"-p", "-d"}}
SEPARATORS = set(";&|()")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)\n[ \t]*\2[ \t]*(?=\n|$)", re.DOTALL)
HEREDOC_TOKEN = "\x03"  # a control character: cannot come from the text itself
CAT_SUBSTITUTION = re.compile(r"\$\(\s*cat\s+([^\s;)]+)[\s;]*\)")
EXPANSION = re.compile(r"\$|`")
LITERAL = {"$": "\x01", "`": "\x02"}
WRAPPERS = {"timeout", "env", "sudo", "nice", "nohup", "command", "exec", "time"}
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until"}  # `for n in 1 2; do gh pr comment $n`
# command names, not parts of a flag, path or file name (`gh pr checks --watch`, `~/.ssh/config`)
NESTED_SHELL = re.compile(
    r"(?<![\w.-])(?:(?:ba|z|da|k)?sh(?:\.exe)?(?![\w./-])[^;&|]*\s-\w*c\b|(?:eval|xargs|su|ssh|parallel|watch|script)(?:\.exe)?(?![\w./-]))"
    r"|\bfind\b[^;&|]*-exec"
)
RESTORE = {ord(v): k for k, v in LITERAL.items()}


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


def ship_settings():
    """PUBLIC_CHECK_PATTERNS and SHIP_PUBLIC_REPOS as scripts/ship.config.sh resolves them."""
    res = subprocess.run(
        ["bash", "-c", 'source scripts/ship.config.sh >/dev/null 2>&1; '
         'printf "%s\\n%s" "${PUBLIC_CHECK_PATTERNS:-}" "${SHIP_PUBLIC_REPOS:-}"'],
        cwd=ROOT, capture_output=True, text=True,
    )
    patterns, _, repos = res.stdout.partition("\n")
    return os.environ.get("PUBLIC_CHECK_PATTERNS") or patterns.strip(), {normalize_repo(r) for r in repos.split()}


def prepare(command):
    """Shell text ready for shlex: heredoc bodies cut out (scanned whole), comments dropped, backslash-newlines
    joined, unquoted newlines turned into `;`, `$` and backticks inside single quotes marked literal."""
    heredocs = []

    def cut(match):
        if not match.group(1) and EXPANSION.search(match.group(4)):
            raise ValueError("an unquoted heredoc expands $ or backticks")
        heredocs.append(match.group(4))
        return f" {HEREDOC_TOKEN} {match.group(3)}"

    text = HEREDOC.sub(cut, command)
    out, skeleton, quote, i, word_start = [], [], None, 0, True
    while i < len(text):
        c = text[i]
        if quote is None and c == "#" and word_start:  # a comment; a backslash at its end does not continue it
            i = text.find("\n", i) if "\n" in text[i:] else len(text)
            continue
        if quote != "'" and text.startswith("\\\n", i):
            i += 2
            continue
        word_start = quote is None and (c in " \t\n" or c in SEPARATORS)
        if quote != "'" and c == "\\" and i + 1 < len(text):
            out.append(text[i : i + 2])
            skeleton.append("  " if quote else text[i : i + 2])
            i += 2
            continue
        if quote is None:
            if c in "'\"":
                quote = c
            elif c == "\n":
                c = " ; "
        elif c == quote:
            quote = None
        elif quote == "'" and c in LITERAL:
            c = LITERAL[c]
        out.append(c)
        skeleton.append(" " if quote and c != quote else c)
        i += 1
    return "".join(out), heredocs, "".join(skeleton)


def gh_calls(command, cwd):
    """(folder, inline env, words) for each gh text call. Raises ValueError when the command cannot be parsed."""
    shell, heredocs, skeleton = prepare(command)
    lexer = shlex.shlex(shell, posix=True, punctuation_chars="".join(sorted(SEPARATORS)))
    lexer.whitespace_split = True
    lexer.commenters = ""
    segments, current = [], []
    for token in lexer:
        if token and set(token) <= SEPARATORS:
            segments.append(current)
            current = []
        elif token not in ("", "$", "{", "}", "!"):
            current.append(token)
    segments.append(current)
    calls, folder, env_changed = [], Path(cwd), False  # folder None: not known
    for words in segments:
        if not words:
            continue
        if any(w in ("cd", "pushd", "popd") for w in words):
            # subshells and pipelines make the folder uncertain, so the target is unknown; the segment is still
            # searched for a gh call below
            env_changed = True
            if words[0] in ("cd", "pushd") and len(words) == 2 and not words[1].startswith("-") and folder is not None:
                folder = folder / os.path.expanduser(words[1])  # body files resolve after a plain `cd <dir>`
            else:
                folder = None  # builtin cd, cd -P, cd as an argument: the folder is not known
        found = False
        for i, w in enumerate(words):
            if w.strip("`").rsplit("/", 1)[-1] == "gh" and i + 2 < len(words) and words[i + 2] in SUBCOMMANDS.get(words[i + 1], ()):
                env = dict(x.split("=", 1) for x in words[:i] if re.match(r"^[A-Za-z_]\w*=", x))
                calls.append((folder, env, env_changed, (words[i + 1], words[i + 2]), words[i + 3 :]))
                found = True
                break
            if w.startswith("GH_REPO=") or w in KEYWORDS:
                continue
            if w in WRAPPERS or (i > 0 and words[i - 1] in WRAPPERS and re.match(r"^(-\S*|\d+[smhd]?)$", w)):
                env_changed = True  # timeout 30 gh, env -C dir gh, sudo gh: may change folder or env, target unknown
                continue
            if not re.match(r"^[A-Za-z_]\w*=", w):
                break  # gh only counts as the command word of the segment
        if not found and ("GH_REPO" in " ".join(words) or words[:2] == ["set", "-a"]):
            env_changed = True  # export, a bare assignment, unset, declare: the target is no longer known
    # every gh text call outside quotes must have been understood, and none may hide in a nested shell
    if len(GH_TEXT.findall(skeleton)) > len(calls) or (GH_TEXT.search(command) and NESTED_SHELL.search(skeleton)):
        raise ValueError("a gh text call was not parsed")
    return calls, heredocs


def parse_flags(command, words):
    """gh flags positionally: the value of a flag that takes one is never read as a flag. Positional words are kept
    under the key None."""
    takes_value = VALUE_FLAGS - SWITCHES.get(command, set())
    flags, i = {}, 0
    while i < len(words):
        w = words[i]
        if w in takes_value:
            if i + 1 < len(words):
                flags.setdefault(w, []).append(words[i + 1])
            i += 2
            continue
        if w.startswith("--") and "=" in w:
            name, value = w.split("=", 1)
            flags.setdefault(name, []).append(value)
        elif w.startswith("-") and not w.startswith("--") and len(w) > 2 and w[:2] in takes_value:
            flags.setdefault(w[:2], []).append(w[2:].removeprefix("="))  # attached: -bTEXT
        elif not w.startswith("-"):
            flags.setdefault(None, []).append(w)
        i += 1
    return flags


def values(flags, names):
    return [v for name in names for v in flags.get(name, [])]


def resolve(folder, name):
    """A readable file for name, or None: a relative name needs a known folder."""
    path = Path(os.path.expanduser(name))
    if not path.is_absolute():
        if folder is None:
            return None
        path = folder / path
    return path if path.is_file() else None


def target_repo(folder, env, env_changed, command, flags):
    # gh takes the repository from a PR or issue URL selector, whatever the folder or --repo say
    positional = flags.get(None, [])
    urls = [m.group(1) for w in positional if (m := SELECTOR_URL.match(w))]
    named = urls[:1] or values(flags, REPO_FLAGS)[-1:] or ([env["GH_REPO"]] if "GH_REPO" in env else [])
    if named:
        # a variable or substitution in the name: unknown target
        return None if re.search(r"[$`\x01\x02]", named[0]) else normalize_repo(named[0])
    if command[0] in ("pr", "issue") and any(re.search(r"[$`]", w) for w in positional):
        return None  # a selector with a variable ("$PR_URL") may be a URL of a public repository (a release tag cannot)
    if env_changed or folder is None:
        return None
    if os.environ.get("GH_REPO"):
        return normalize_repo(os.environ["GH_REPO"])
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
        calls, heredocs = gh_calls(command, payload.get("cwd") or os.getcwd())
    except ValueError:
        return block("this command sends text with gh, but the hook cannot parse it to check that text; run gh as its "
                     "own command and put the text in a --body-file")
    if not calls:
        return 0  # gh is only mentioned inside quotes, e.g. grep "gh pr create"

    text = list(heredocs)
    scanned = False
    for folder, env, env_changed, command_name, words in calls:
        flags = parse_flags(command_name, words)
        target = target_repo(folder, env, env_changed, command_name, flags)
        if public_repos and target is not None and target not in public_repos:
            continue
        scanned = True
        for value in values(flags, TEXT_FLAGS):
            rest = value
            for match in CAT_SUBSTITUTION.finditer(value):
                name = match.group(1)
                if name != HEREDOC_TOKEN:
                    path = resolve(folder, name)
                    if path is None:
                        return block(f"cannot read `{name}` from `$(cat ...)` to check it; use --body-file <absolute path>")
                    text.append(path.read_text(errors="replace"))
                rest = rest.replace(match.group(0), " ")
            if EXPANSION.search(rest):
                return block("the text uses a shell variable or command substitution this hook cannot read; write the "
                             "text into a file and pass it with --body-file <absolute path>")
            text.append(value.translate(RESTORE))
        for name in values(flags, FILE_FLAGS):
            if name == "-":
                if not heredocs:
                    return block("the body comes from stdin, which this hook cannot read; use --body-file <file> or a "
                                 "heredoc in the same command")
                continue
            path = resolve(folder, name)
            if path is None:
                return block(f"cannot read the body file `{name}` now, before the command runs; write the file in an "
                             "earlier command and pass its absolute path, or use --body-file - with a heredoc")
            text.append(path.read_text(errors="replace"))
    if not scanned:
        return 0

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
