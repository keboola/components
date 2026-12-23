"""Scan VCR cassettes and expected outputs for unredacted secrets and personal data (AGENTS.md hard rule 4).

Used by `tools/component cassettes`. `--changed` scans only the changed files; otherwise a folder's files: everything under a `cassettes/` directory
inside `tests/`, `tests/functional*/*/expected/**` and the test inputs `tests/functional*/*/source/data/config.json`.

Categories (output is `<path>:<line>: <category>`, the matched text is never printed):
  auth-header   Authorization, Cookie, Set-Cookie, API-key header with a value that is not redacted
  secret-key    access, refresh or id token, client secret, password, API key or signature with a real value
                (JSON body, query string)
  private-key   a PEM or PGP private key block with a body (an armor line alone, as in an error message, is not)
  jwt           a JWT-shaped string
  email         an email address outside the reserved example domains (git@github.com of an SSH clone URL is not one)
  local-secret  the literal value of a `#` key from the folder's data/config.json or secrets.json (compared only)
  local-path    an absolute home directory with the OS user name (`/home/<user>/`, `/Users/<user>/`, `C:\\Users\\<user>\\`),
                as a recorded traceback holds. Reported only in files that differ from the base (new, changed or
                untracked), in every mode: existing files on the base stay as they are.

A value counts as redacted when it is empty, only mask characters, or a whole-value placeholder (REDACTED, ***, <token>,
{{token}}, ${{ secrets.X }}, dummy, PLACEHOLDER_SECRET, your_api_key, ...), mask characters plus placeholder words
(XXXXX-TOKEN), or a URI of a local or reserved host without user info or a token-like path segment
(mongomock://localhost, https://api.example.com/v1); a placeholder word inside a longer value does not count.
There is no allowlist: redact a finding, or fix the scanner when it flags something that is not a secret.
"""

import bisect
import json
import re
import subprocess
import sys
from collections import Counter
from itertools import chain
from pathlib import Path

CATEGORIES = ("auth-header", "secret-key", "private-key", "jwt", "email", "local-secret", "local-path")

PLACEHOLDER = re.compile(
    r"^(?:[*xX#._\-\s]*|[*\[\]_\-\s]*redact(?:ed)?[*\[\]_\-\s]*|<[^>]*>|\$?\{\{[^{}]*\}\}|\$\{[^{}]*\}|%\w+%"
    r"|\[[A-Za-z_ -]{1,20}\]|%env\([^)]*\)%|(?-i:\$\{?[A-Z][A-Z0-9_]*\}?)"
    r"|dummy|fake|placeholder|changeme|token|secret|password|string|test|example|null|none|true|false)$",
    re.I,
)
# a test word, then at most three short words that are all lower case or all upper case, then up to three digits
_LEAD = "test|dummy|fake|mock|placeholder|redacted|invalid|bad|wrong|sample|example|your"
WORDLIKE = re.compile(
    rf"^(?=.{{1,40}}$)(?:(?:{_LEAD})(?:[_ -]?[a-z]{{1,12}}){{0,3}}|(?:{_LEAD.upper()})(?:[_ -]?[A-Z]{{1,12}}){{0,3}})"
    r"[_-]?\d{0,3}$"
)
MASK_PART = re.compile(r"^[*xX#]+$")
RESERVED_HOST = (
    r"(?:localhost|127\.0\.0\.1|\[::1\]|(?:[\w-]+\.)*(?:example|test|invalid|localhost)"
    r"|(?:[\w-]+\.)*example\.(?:com|org|net))"
)
# scheme://reserved-host[:port][/path]: no user info, no query string (path segments: see is_local_uri)
LOCAL_URI = re.compile(rf"^[a-z][a-z0-9+.-]*://{RESERVED_HOST}(?::\d+)?(?P<path>/[^\s?#@]*)?$", re.I)
SCHEME = re.compile(r"^(?:bearer|basic|token|apikey|digest|oauth|sso-key)\s+", re.I)
COOKIE_ATTRS = {"path", "domain", "expires", "max-age", "samesite", "secure", "httponly", "version", "priority"}

HEADER_NAMES = r"authorization|proxy-authorization|cookie|set-cookie|[\w-]*-(?:token|api-key|secret)|api-key"
KEY_NAMES = (
    r"(?:(?<![a-z])id|access|refresh|auth|session)[_-]?token|(?<![\w-])token|[a-z_]*secret|password|passwd"
    r"|api[_-]?key|private[_-]?key|x-amz-signature|signature"
)
HASH_KEY = r"\#[\w.-]*"  # any `#` key is a Keboola secret by convention

# header, JSON (`"Authorization": ["v"]`, also escaped inside a string) or YAML (`authorization:\n  - v`)
HEADER_RX = re.compile(
    rf'(?P<q>\\*["\']?)(?P<name>{HEADER_NAMES})(?P=q)\s*:\s*(?:\[(?P<list>[^\]]*)\]|(?P<one>"(?:[^"\\]|\\.)*"|[^\n]*)'
    r"(?P<yaml>(?:\n[ \t]*-[ \t]+[^\n]*)*))",
    re.I,
)
STRING_RX = re.compile(r'"((?:[^"\\]|\\.)*)"')
STRING_TAIL_RX = re.compile(r'((?:[^"\\]|\\.)*)"')
# key: "value" in JSON (also escaped), key=value in a query string or form body
KEY_JSON_RX = re.compile(rf'(?P<k>{KEY_NAMES}|{HASH_KEY})\\*["\']\s*:\s*\\*"(?P<v>[^"\\]*)', re.I)
KEY_YAML_RX = re.compile(
    rf"^[ \t-]*[\"']?(?P<k>{KEY_NAMES}|{HASH_KEY})[\"']?[ \t]*:[ \t]*[\"']?(?P<v>[^\"'\s#][^\"'\n]*)", re.I | re.M
)
KEY_QUERY_RX = re.compile(rf"(?<![\w-])(?P<k>{KEY_NAMES})=(?P<v>[^&\"'\s\\;]*)", re.I)
# the armor line, optional headers (Proc-Type, DEK-Info, Version), then a base64 body run (with a digit, + or /, so a
# long identifier is not one). A quote ends the search (a message naming the armor line), unless it only joins two
# string literals ("...-----\n" "MIIE...", '...' . '...')
PEM_RX = re.compile(
    r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----(?:(?!-----END)(?:[^\"'`]|[\"'`][\s+.]*[\"'`])){0,300}?"
    r"(?=[A-Za-z0-9+/]{24})[A-Za-z]{0,64}[0-9+/]"
)
JWT_RX = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*")
EMAIL_RX = re.compile(r"(?<![\w.%+-])[\w.%+-]+@(?P<domain>[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
RESERVED_TLDS = {"test", "example", "invalid", "localhost"}
RESERVED_DOMAINS = {"example.com", "example.org", "example.net"}
# GitHub's SSH user in a clone URL (`"ssh_url": "git@github.com:owner/repo.git"`), not a mailbox; only this exact address
NOT_ADDRESSES = {"git@github.com"}
FILE_TLDS = {"png", "jpg", "jpeg", "gif", "svg", "webp", "ico", "css", "js", "json", "html", "txt", "csv", "woff", "woff2"}
# OData annotation keys such as `Prop@odata.type` look like addresses but are not
ODATA_ANNOTATIONS = {
    f"odata.{name}"
    for name in (
        "context count nextlink deltalink etag type id editlink readlink mediaeditlink mediareadlink "
        "mediacontenttype mediaetag navigationlink associationlink"
    ).split()
}
MIN_LOCAL_SECRET = 6

# An absolute home directory followed by more path. Not inside a URL or resource path (`/scim/v2/Users/x/`,
# `root:/Users/x/`): a word character, dot, percent, colon or dash right before it rules that out. A name is any run of
# characters but a separator, quote or space (accented ones raw or JSON-escaped as `\u00e9`); a Windows profile name
# may also hold a space. A name that is only `*` is already masked. Windows: drive, `Users`, name, one separator used
# throughout (`\`, JSON-escaped `\\`, or `/`).
# Under `/home/` only, a name that is a top-level directory of the component folder is not a user: an image that
# copies the folder into `/home/` puts its code at `/home/<that directory>/`.
_NAME = r'(?:\\u[0-9a-fA-F]{4}|[^\\/"\s])+'
_WIN_NAME = r'(?:\\u[0-9a-fA-F]{4}|[^\\/"\n\t])+'
LOCAL_PATH_RX = re.compile(
    rf"(?<![\w.%:-])(?:/(?:home|Users)/(?!\*+/)(?P<name>{_NAME})/"
    rf"|[A-Za-z]:(?P<sep>\\\\|\\|/)(?i:Users)(?P=sep)(?!\*+(?P=sep)){_WIN_NAME}(?P=sep))"
)


def is_redacted(value):
    value = SCHEME.sub("", value.strip()).strip("\"'\\ ")
    return bool(
        PLACEHOLDER.match(value)
        or WORDLIKE.match(value)
        or is_local_uri(value)
        or is_masked_word(value)
    )


def is_local_uri(value):
    """A URI of a local or reserved host (mongomock://localhost) whose path holds no token-like segment."""
    m = LOCAL_URI.match(value)
    if not m:
        return False
    segments = (m["path"] or "").split("/")
    return not any(len(s) >= 16 and re.search(r"\d", s) and re.search(r"[A-Za-z]", s) for s in segments)


def is_masked_word(value):
    """Mask characters with placeholder words, such as XXXXX-TOKEN or ***_secret: at least one mask part."""
    parts = [p for p in re.split(r"[-_.:\s]+", value) if p]
    return any(MASK_PART.match(p) for p in parts) and all(MASK_PART.match(p) or PLACEHOLDER.match(p) for p in parts)


def is_container(text):
    """Text that is a JSON object or array, or opens one that continues on the next lines (inner keys are matched alone)."""
    text = text.strip().rstrip(",").strip()
    if text in ("{", "["):
        return True
    if re.match(r'[{\[]\s*"[^"\n]*"\s*:', text):
        return True
    try:
        return isinstance(json.loads(text), (dict, list))
    except ValueError:
        return False


def is_container_string(text, pos):
    """The JSON string that starts at text[pos] (just after its opening quote) decodes to a JSON object or array."""
    m = STRING_TAIL_RX.match(text, pos)
    try:
        inner = json.loads(f'"{m[1]}"') if m else None
        return isinstance(inner, str) and isinstance(json.loads(inner), (dict, list))
    except ValueError:
        return False


def header_is_leak(name, value, redacted=is_redacted):
    if name.lower() in ("cookie", "set-cookie"):
        for part in value.split(";"):
            key, eq, val = part.strip().partition("=")
            if eq and key.strip().lower() not in COOKIE_ATTRS and not redacted(val):
                return True
        return False
    return not redacted(value)


def email_is_example(domain):
    domain = domain.lower()
    tld = domain.rsplit(".", 1)[-1]
    if tld in FILE_TLDS:
        return True
    return tld in RESERVED_TLDS or domain in ODATA_ANNOTATIONS or any(domain == d or domain.endswith("." + d) for d in RESERVED_DOMAINS)


def local_secrets(folder_path):
    """Literal values of `#` keys in the folder's data/config.json and secrets.json. Held in memory, never printed."""
    found, errors = set(), []

    def walk(node, secret_ctx):
        if isinstance(node, dict):
            for key, val in node.items():
                walk(val, secret_ctx or str(key).startswith("#"))
        elif isinstance(node, list):
            for val in node:
                walk(val, secret_ctx)
        elif isinstance(node, str) and secret_ctx and len(node) >= MIN_LOCAL_SECRET and not is_redacted(node):
            found.add(node)

    for name in ("data/config.json", "secrets.json"):
        path = folder_path / name
        if path.is_file():
            try:
                walk(json.loads(path.read_text()), False)
            except (OSError, ValueError):  # fail closed: a broken file must not silently disable the comparison
                errors.append(path)
    return found, errors


def scan_text(text, secrets=(), redacted=is_redacted):
    """Yield (offset, category) for every finding. Cheap substring checks first: cassettes can be megabytes.

    `redacted(value)` decides that a header or key value is not a secret (tools/diff_secrets.py passes a looser one for
    code and test fixtures)."""
    low = text.lower()
    if any(h in low for h in ("authorization", "cookie", "api-key", "-token", "-secret")):
        for m in HEADER_RX.finditer(text):
            if m["list"] is not None:
                try:
                    items = json.loads(f"[{m['list']}]")
                except ValueError:
                    items = None
                if items and all(isinstance(i, dict) for i in items):  # config objects, not header values
                    continue
                if items is not None:
                    values = [i for i in items if isinstance(i, str)]
                else:
                    values = STRING_RX.findall(m["list"]) or [m["list"]]
            elif m["yaml"]:
                values = [v.strip().lstrip("-").strip() for v in (m["one"] + m["yaml"]).split("\n") if v.strip()]
            else:
                one = m["one"].strip()
                if one.startswith("{") and is_container(one):  # a config object named `authorization`, not a header
                    continue
                values = [one.lstrip("-").strip().strip('"') if one.startswith("- ") else one.strip('"')]
            if any(header_is_leak(m["name"], v, redacted) and v.strip() for v in values):
                yield m.start("name"), "auth-header"
    if any(k in low for k in ("token", "secret", "password", "passwd", "key", "signature", "#")):
        for rx in (KEY_JSON_RX, KEY_QUERY_RX, KEY_YAML_RX):
            for m in rx.finditer(text):
                if not m["v"] or redacted(m["v"]):
                    continue
                if m["v"][0] in "{[" and rx is not KEY_QUERY_RX:  # a nested object: its inner keys are matched on their own
                    if rx is KEY_JSON_RX or text[m.start("v") - 1] in "\"'":
                        nested = is_container_string(text, m.start("v"))
                    else:
                        nested = is_container(text[m.start("v") : text.find("\n", m.start("v")) % (len(text) + 1)])
                    if nested:
                        continue
                yield m.start("v"), "secret-key"
    if "-----BEGIN" in text:
        for m in PEM_RX.finditer(text):
            yield m.start(), "private-key"
    if "eyJ" in text:
        for m in JWT_RX.finditer(text):
            yield m.start(), "jwt"
    if "@" in text:
        for m in EMAIL_RX.finditer(text):
            if not email_is_example(m["domain"]) and m[0] not in NOT_ADDRESSES:
                yield m.start(), "email"
    for secret in secrets:
        for variant in {secret, json.dumps(secret)[1:-1]}:
            start = text.find(variant)
            while start != -1:
                yield start, "local-secret"
                start = text.find(variant, start + len(variant))


def local_path_offsets(text, own_dirs=frozenset()):
    """Offsets of absolute home directories in `text` (cheap substring check first); a name in `own_dirs` (the
    top-level directories of the component folder) right under `/home/` is image code, not a user."""
    low = text.lower()
    if "/home/" in low or "users" in low:
        for m in LOCAL_PATH_RX.finditer(text):
            if not (m[0].startswith("/home/") and m["name"] in own_dirs):
                yield m.start()


def is_target(parts):
    """parts = path below a component's tests/ directory: a cassette, an expected output or a test input config."""
    if "cassettes" in parts[:-1]:
        return True
    if len(parts) > 3 and parts[0].startswith("functional") and parts[2] == "expected":
        return True
    return len(parts) == 5 and parts[0].startswith("functional") and tuple(parts[2:]) == ("source", "data", "config.json")


def folder_files(folder_path):
    """Cassette and expected-output files of one component folder."""
    tests = folder_path / "tests"
    if not tests.is_dir():
        return []
    return [p for p in sorted(tests.rglob("*")) if p.is_file() and is_target(p.relative_to(tests).parts)]


def changed_targets(root, base):
    """Changed cassette, expected-output and test-input files as {folder: [Path]}. Exits 2 when git fails (never an empty result)."""

    def git(*args):
        res = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True)
        if res.returncode:
            sys.stderr.write(res.stderr)
            print(f"cassettes: git {args[0]} failed", file=sys.stderr)
            sys.exit(2)
        return [item for item in res.stdout.split("\0") if item]

    names = git("diff", "--name-only", "-z", f"{base}...HEAD")
    skip_next = False
    for item in git("status", "--porcelain", "-z", "--untracked-files=all"):
        if skip_next:  # a rename or copy lists its old path as a separate entry
            skip_next = False
            continue
        names.append(item[3:])
        skip_next = item[0] in "RC" or item[1] in "RC"
    out = {}
    for name in sorted(set(names)):
        parts = name.split("/")
        if len(parts) > 4 and parts[0] == "components" and parts[2] == "tests" and is_target(parts[3:]):
            if (root / name).is_file():
                out.setdefault(parts[1], []).append(root / name)
    return out


def counts_by_category(counts, category):
    return sum(n for (_, c), n in counts.items() if c == category)


def run(root, folders=(), files=None, summary=False, base="origin/main"):
    """Scan whole folders, or only `files` ({folder: [Path]}, for --changed). Exit 0 clean, 1 findings, 2 error.

    `local-path` is reported only for files that differ from `base`: every scanned file with `files`, else those that
    `changed_targets` lists."""
    counts = Counter()  # (folder, category) -> number of findings
    scanned, errors = 0, 0
    targets = files if files is not None else {f: folder_files(root / "components" / f) for f in folders}
    differing = None if files is not None else {p.resolve() for ps in changed_targets(root, base).values() for p in ps}
    for folder, paths in targets.items():
        secrets, bad = local_secrets(root / "components" / folder)
        own_dirs = {d.name for d in (root / "components" / folder).iterdir() if d.is_dir()}
        for path in bad:
            print(f"{path.relative_to(root).as_posix()}: unreadable-config")
            errors += 1
        for path in paths:
            rel = path.relative_to(root).as_posix()
            try:
                data = path.read_bytes()
            except OSError:
                print(f"{rel}: unreadable")
                errors += 1
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:  # fail closed: still scan what is there
                text = data.decode("latin-1")
            scanned += 1
            newlines = None
            seen = set()
            findings = scan_text(text, secrets)
            if differing is None or path.resolve() in differing:
                findings = chain(findings, ((o, "local-path") for o in local_path_offsets(text, own_dirs)))
            for offset, category in findings:
                if newlines is None:
                    newlines = [m.start() for m in re.finditer("\n", text)]
                line = bisect.bisect_left(newlines, offset) + 1
                if (line, category) in seen:
                    continue
                seen.add((line, category))
                counts[(folder, category)] += 1
                if not summary:
                    print(f"{rel}:{line}: {category}")
    total = sum(counts.values())
    if summary:
        for (folder, category), n in sorted(counts.items()):
            print(f"{folder} {category} {n}")
    if errors:
        print(f"cassettes ERROR: {errors} unreadable file(s); a file that cannot be scanned is not a pass", file=sys.stderr)
        return 2
    if total:
        if counts_by_category(counts, "local-path"):
            print(
                "local-path: a traceback path: delete that case's folder and record it again with "
                "`tools/component record <folder>` (an existing case is skipped); "
                "a path from a fixture or an API answer: fix that source (or a sanitizer) and record again; "
                "never edit a recording by hand",
                file=sys.stderr if summary else sys.stdout,
            )
        print(
            f"cassettes FAILED: {total} finding(s) in {len({f for f, _ in counts})} folder(s), {scanned} file(s) scanned. "
            "Redact in the recorder's sanitizers and re-record. If it is not a secret, fix the scanner in a kit PR.",
            file=sys.stderr if summary else sys.stdout,
        )
        return 1
    print(f"cassettes OK: {len(targets)} folder(s), {scanned} file(s) scanned")
    return 0
