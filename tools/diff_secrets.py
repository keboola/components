"""Scan the lines a branch adds, in every changed file, for secrets (AGENTS.md hard rule 4).

Used by `tools/component secrets`. Reuses the scanner and the allow file of `tools/component cassettes`
(tools/cassette_check.py, tools/cassettes.allow). Only added lines are scanned (committed, uncommitted and untracked
files, against the merge base), so legacy content never fails a branch that does not touch it.

Output is `<path>:<line>: <category>`; the matched text is never printed. Categories: private-key, jwt,
local-secret (the literal `#` values of the folder's data/config.json) in every text file; auth-header and secret-key
only in data files (json, yaml, env, ... and anything in tests/), because in source code `password=config.password`
is not a secret. Personal data (email) stays the cassette check's job. Exit 0 clean, 1 findings, 2 error.
"""

import bisect
import re
import subprocess
import sys
from pathlib import Path

import cassette_check as cc

CODE_CATEGORIES = {"private-key", "jwt", "local-secret"}
DATA_CATEGORIES = CODE_CATEGORIES | {"auth-header", "secret-key"}
DATA_SUFFIXES = {".json", ".yaml", ".yml", ".env", ".ini", ".cfg", ".conf", ".properties", ".toml", ".har", ".xml", ".txt"}
HUNK_RX = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class GateError(Exception):
    """Something the check cannot decide: exit 2, never a pass."""


def git(root, *args, check=True):
    res = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True)
    if check and res.returncode:
        raise GateError(f"git {args[0]} failed: {res.stderr.decode('utf-8', 'replace').strip()}")
    return res


def merge_base(root, base):
    return git(root, "merge-base", base, "HEAD").stdout.decode().strip()


def is_data_file(rel):
    path = Path(rel)
    return path.suffix.lower() in DATA_SUFFIXES or path.name.startswith(".env") or "tests" in path.parts


def parse_added(diff):
    """[(path, first_line, [added lines])], one per hunk of a `git diff -U0` text."""
    blocks, path, old_left, new_left = [], None, 0, 0
    for line in diff.split("\n"):
        if old_left > 0 or new_left > 0:  # inside a hunk: count lines, so content like `+++ x` is not a header
            if line.startswith("+"):
                new_left -= 1
                blocks[-1][2].append(line[1:])
            elif line.startswith("-"):
                old_left -= 1
            continue
        if line.startswith("+++ "):
            name = line[4:].split("\t")[0]
            path = name[2:] if name.startswith("b/") else None  # /dev/null: a deleted file
        elif line.startswith("@@") and path:
            m = HUNK_RX.match(line)
            if not m:
                raise GateError("cannot parse a git diff hunk header")
            old_left = int(m[1]) if m[1] is not None else 1
            new_left = int(m[3]) if m[3] is not None else 1
            if new_left:
                blocks.append((path, int(m[2]), []))
    return blocks


def added_blocks(root, base_sha):
    diff = git(root, "diff", "-U0", "--no-color", "--no-renames", "--no-ext-diff", base_sha).stdout
    blocks = parse_added(diff.decode("utf-8", "replace"))
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout
    for name in sorted(p for p in untracked.decode("utf-8", "replace").split("\0") if p):
        try:
            data = (root / name).read_bytes()
        except OSError as e:
            raise GateError(f"{name}: unreadable ({e.strerror})")
        if b"\0" not in data:
            blocks.append((name, 1, data.decode("utf-8", "replace").split("\n")))
    return blocks


def run(root, base, folders=()):
    """Scan the added lines (of `folders` only when given). Returns 0, 1 or 2."""
    try:
        return _run(root, base, set(folders))
    except GateError as e:
        print(f"secrets ERROR: {e}; a check that cannot decide is not a pass", file=sys.stderr)
        return 2


def _run(root, base, folders):
    allowed = cc.load_allowlist(root)
    local = {}  # folder -> literal secrets, held in memory only
    findings, seen, scanned = 0, set(), set()
    for path, first, lines in added_blocks(root, merge_base(root, base)):
        parts = path.split("/")
        folder = parts[1] if len(parts) > 2 and parts[0] == "components" else None
        if folders and folder not in folders:
            continue
        if folder and folder not in local:
            local[folder], bad = cc.local_secrets(root / "components" / folder)
            if bad:
                raise GateError(f"{bad[0].relative_to(root).as_posix()}: unreadable or invalid JSON")
        scanned.add(path)
        wanted = DATA_CATEGORIES if is_data_file(path) else CODE_CATEGORIES
        text = "\n".join(lines)
        newlines = [m.start() for m in re.finditer("\n", text)]
        for offset, category in cc.scan_text(text, local.get(folder, ())):
            line = first + bisect.bisect_left(newlines, offset)
            if category not in wanted or cc.is_allowed(path, category, allowed) or (path, line, category) in seen:
                continue
            seen.add((path, line, category))
            findings += 1
            print(f"{path}:{line}: {category}")
    if findings:
        print(
            f"secrets FAILED: {findings} finding(s) in the lines this branch adds. Remove the value and rotate it "
            "if it was real; a maintainer can allowlist a false positive in tools/cassettes.allow.",
            file=sys.stderr,
        )
        return 1
    print(f"secrets OK: added lines of {len(scanned)} file(s) scanned")
    return 0
