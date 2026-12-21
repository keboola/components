"""Scan the lines a branch adds, in every changed file, for secrets (AGENTS.md hard rule 4).

Used by `tools/component secrets`. Reuses the scanner of `tools/component cassettes` (tools/cassette_check.py).
There is no allowlist. Only added lines are scanned (committed, uncommitted and untracked
files, against the merge base), so legacy content never fails a branch that does not touch it.

One line is a setting, not a secret, although its key ends in `-token`: the GitHub Actions permission
`id-token: write` (or `none`) in a workflow file. Only that exact line is left out (`ID_TOKEN_PERMISSION_RX`).

Output is `<path>:<line>: <category>`; the matched text is never printed. Categories: private-key, jwt, local-secret
(the literal `#` values of the folder's data/config.json), auth-header and secret-key. Personal data (email) stays the
cassette check's job. Exit 0 clean, 1 findings, 2 error.

How strict a value is judged depends on the file:
- data files (json, yaml, env, ...) outside tests/: the cassette check's rule, every value that is not a placeholder;
- source code anywhere (py, php, js, md, ...) and test data (any other file under tests/): only a value that looks
  real (`looks_real`), also in quoted assignments (`password = "..."`, `'api_key' => '...'`). `password=password`,
  `subTest(token=token)`, `"#password": "x"`, `"ghp_x"`, `fake-client-secret-0000` or base64 of `fakekey...` are test
  dummies or code, not secrets; a 40-character random token or a PEM key with a body is flagged wherever it is.
The cassette check still applies the strict rule to cassettes, expected outputs and functional test input configs.
"""

import base64
import binascii
import bisect
import itertools
import re
import subprocess
import sys
from pathlib import Path

import cassette_check as cc

CATEGORIES = {"private-key", "jwt", "local-secret", "auth-header", "secret-key"}
DATA_SUFFIXES = {".json", ".yaml", ".yml", ".env", ".ini", ".cfg", ".conf", ".properties", ".toml", ".har", ".xml", ".txt"}
CODE_SUFFIXES = {
    ".py", ".pyi", ".php", ".phpt", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".java", ".kt", ".scala", ".go",
    ".rb", ".rs", ".cs", ".sh", ".bash", ".zsh", ".ps1", ".sql", ".md", ".rst", ".ipynb", ".twig", ".jinja", ".j2",
}
MIN_REAL = 12  # a shorter value in code or a test fixture is a dummy: real keys and tokens are longer
DUMMY_RX = re.compile(r"fake|dummy|example|sample|placeholder|redacted|changeme|notreal|mock|bogus|invalid", re.I)
WORD_RX = re.compile(r"^([A-Za-z]+)\d{0,3}$")
HUMP_RX = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+")
B64_RUN_RX = re.compile(r"[A-Za-z0-9+/_-]{12,}={0,2}")
JWT_HEADER = re.compile(r'^\{\s*"(?:alg|typ|kid)"')
URI_PASSWORD_RX = re.compile(r"^[a-z][a-z0-9+.-]*://[^:@/\s]*:(?P<pw>[^@/\s]+)@", re.I)
CREDENTIAL_RX = re.compile(r"^(?P<user>[^:\s]{1,64}):(?P<pw>\S+)$")  # user:password, as inside Basic auth
CREDENTIAL_WORD_RX = re.compile(r"pass|pwd|secret|token|key|test", re.I)
# a quoted value assigned in code: password = "...", 'api_key' => '...', $cfg['token'] = '...', token: '...'
ASSIGN_RX = re.compile(
    rf"(?P<k>{cc.KEY_NAMES}|{cc.HASH_KEY})[\"'\]]*[ \t]*(?:=>|:=|=|:)[ \t]*[rbuf]{{0,2}}([\"'])(?P<v>[^\"'\n]+)\2", re.I
)
HUNK_RX = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
# GitHub Actions: `id-token` under `permissions:` says whether a job may ask GitHub for an OIDC token. It is a
# permission level, never a token; GitHub allows the values `write` and `none` for it and nothing else.
# Exact on purpose: a workflow file of the repository, the whole line, the key as GitHub spells it, one of the two
# values, no quotes and no comment. Any other value, a comment after it or another file stays a finding.
# `\r?`: a file saved with CRLF line ends keeps the `\r` on each line here; a line end is not content.
WORKFLOW_FILE_RX = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")
ID_TOKEN_PERMISSION_RX = re.compile(r"^ +id-token: +(?:write|none) *\r?$")


class GateError(Exception):
    """Something the check cannot decide: exit 2, never a pass."""


def git(root, *args, check=True):
    res = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True)
    if check and res.returncode:
        raise GateError(f"git {args[0]} failed: {res.stderr.decode('utf-8', 'replace').strip()}")
    return res


def merge_base(root, base):
    return git(root, "merge-base", base, "HEAD").stdout.decode().strip()


def is_strict_file(rel):
    """A data file outside tests/: every unredacted value counts. Code and test fixtures get `looks_real`."""
    path = Path(rel)
    if path.suffix.lower() in CODE_SUFFIXES or "tests" in path.parts:
        return False
    return path.suffix.lower() in DATA_SUFFIXES or path.name.startswith(".env")


def decoded_text(run):
    """The text a base64 run decodes to, or None for binary or not base64."""
    raw = run.rstrip("=")
    urlsafe = "-" in raw or "_" in raw
    if urlsafe and ("+" in raw or "/" in raw):
        return None
    try:
        data = base64.b64decode(raw + "=" * (-len(raw) % 4), altchars=b"-_" if urlsafe else None, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(data) >= 8 and all(32 <= b < 127 for b in data):
        return data.decode("ascii")
    return None


def looks_real(value, depth=0):
    """A value from code or a test fixture that looks like a real secret: a whitespace-separated token that is long
    enough, not a placeholder, and has a part that is not a word, a number or base64 of dummy text (`fakekey...`,
    `test:test`, a JWT header)."""
    value = cc.SCHEME.sub("", value.strip()).strip("\"'\\ ").rstrip(",;)]}").strip()
    if cc.is_redacted(value):
        return False
    return any(_token_looks_real(t, depth) for t in re.split(r"(?:\s|\\[nrt])+", value))


def _token_looks_real(value, depth):
    value = value.strip("\"'`\\").rstrip(",;.)]}")
    uri = URI_PASSWORD_RX.match(value)
    if uri:  # judge the password, not the host: db.example.com does not make a real password a dummy
        value = uri["pw"]
    if len(value) < MIN_REAL or cc.is_redacted(value) or DUMMY_RX.search(value):
        return False

    def drop_encoded_dummy(m):
        text = decoded_text(m[0])
        if text is None or JWT_HEADER.match(text):
            return m[0] if text is None else " "
        cred = CREDENTIAL_RX.match(text)
        dummy = not credential_looks_real(cred) if cred else depth < 1 and not looks_real(text, depth + 1)
        return " " if dummy else m[0]

    parts = [p for p in re.split(r"[^A-Za-z0-9]+", B64_RUN_RX.sub(drop_encoded_dummy, value)) if p]
    # a password with symbols (aB3$kL9!mN2@) has only short parts: judge them together when they hold a digit
    short = "".join(p for p in parts if len(p) < 4)
    mixed = len(short) >= 8 and any(c.isdigit() for c in short) and not is_word(short)
    return mixed or any(not is_word(p) for p in parts if len(p) >= 4)


def credential_looks_real(cred):
    """user:password (decoded Basic auth): a passphrase of plain words is still a password, so no word rule here."""
    pw = cred["pw"]
    if len(pw) < 8 or pw == cred["user"] or cc.is_redacted(pw) or DUMMY_RX.search(pw):
        return False
    return not CREDENTIAL_WORD_RX.search(pw)


def code_findings(text):
    """(offset, "secret-key") for a real-looking quoted value assigned to a secret name, which the cassette check's
    JSON, YAML and query patterns miss in code (`password = "..."`, `'api_key' => '...'`)."""
    if not any(k in text.lower() for k in ("token", "secret", "password", "passwd", "key", "signature", "#")):
        return
    for m in ASSIGN_RX.finditer(text):
        if looks_real(m["v"]):
            yield m.start("v"), "secret-key"


def is_word(part):
    """A name, not a key: a short number, or letters with up to 3 digits after them in one case (up to 24 letters)
    or CamelCase (clientId, GraphQL, TSecretValue, HTTPServer). Random keys mix digits in, or switch case so often
    that a hump inside the part is shorter than 3 letters."""
    if part.isdigit():
        return len(part) < 16 or len(set(part)) <= 2
    m = WORD_RX.match(part)
    if not m:
        return False
    letters = m[1]
    if letters.islower() or letters.isupper():
        return len(letters) <= 24
    humps = HUMP_RX.findall(letters)
    return all(len(h) >= 3 for h in humps[1:-1])


def is_fixture_dummy(value):
    return not looks_real(value)


def without_id_token_permission(path, lines):
    """`lines` with the GitHub Actions permission line `id-token: write|none` emptied, in a workflow file only.
    The line holds nothing but the key and one of two fixed words, so emptying it hides no value. The line count
    stays the same: findings in the other lines keep their line numbers."""
    if not WORKFLOW_FILE_RX.match(path):
        return lines
    return ["" if ID_TOKEN_PERMISSION_RX.match(line) else line for line in lines]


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
    findings, scanned = 0, set()
    for path, line, category in scan_blocks(root, added_blocks(root, merge_base(root, base)), folders, scanned):
        findings += 1
        print(f"{path}:{line}: {category}")
    if findings:
        print(
            f"secrets FAILED: {findings} finding(s) in the lines this branch adds. Remove the value and rotate it "
            "if it was real. If it is not a secret, fix the scanner in a kit PR.",
            file=sys.stderr,
        )
        return 1
    print(f"secrets OK: added lines of {len(scanned)} file(s) scanned")
    return 0


def scan_blocks(root, blocks, folders=(), scanned=None):
    """Yield (path, line, category) for the findings in `blocks` ([(path, first_line, [lines])])."""
    local = {}  # folder -> literal secrets, held in memory only
    seen = set()
    for path, first, lines in blocks:
        parts = path.split("/")
        folder = parts[1] if len(parts) > 2 and parts[0] == "components" else None
        if folders and folder not in folders:
            continue
        if folder and folder not in local:
            local[folder], bad = cc.local_secrets(root / "components" / folder)
            if bad:
                raise GateError(f"{bad[0].relative_to(root).as_posix()}: unreadable or invalid JSON")
        if scanned is not None:
            scanned.add(path)
        redacted = cc.is_redacted if is_strict_file(path) else is_fixture_dummy
        text = "\n".join(without_id_token_permission(path, lines))
        newlines = [m.start() for m in re.finditer("\n", text)]
        found = cc.scan_text(text, local.get(folder, ()), redacted)
        if redacted is is_fixture_dummy:
            found = itertools.chain(found, code_findings(text))
        for offset, category in found:
            line = first + bisect.bisect_left(newlines, offset)
            if category not in CATEGORIES or (path, line, category) in seen:
                continue
            seen.add((path, line, category))
            yield path, line, category
