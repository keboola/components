"""Scan VCR cassettes and expected outputs for unredacted secrets and personal data (AGENTS.md hard rule 4).

Used by `tools/component cassettes`. Files scanned in a component folder: everything under a `cassettes/` directory
inside `tests/`, and `tests/functional/*/expected/**`.

Categories (output is `<path>:<line>: <category>`, the matched text is never printed):
  auth-header   Authorization, Cookie, Set-Cookie, API-key header with a value that is not redacted
  secret-key    access, refresh or id token, client secret, password, API key or signature with a real value
                (JSON body, query string)
  private-key   a PEM private key block
  jwt           a JWT-shaped string
  email         an email address outside the reserved example domains
  local-secret  the literal value of a `#` key from the folder's data/config.json or secrets.json (compared only)

A value counts as redacted when it is empty, only mask characters, or a plain placeholder (REDACTED, ***, <token>,
{{token}}, dummy, ...). Accepted exceptions: tools/cassettes.allow, one `<path-glob> <category>` per line (fnmatch on
the repo-relative path, category `*` allows all). Never put pattern text or values in it.
"""

import bisect
import fnmatch
import json
import re
import sys
from collections import Counter
from pathlib import Path

CATEGORIES = ("auth-header", "secret-key", "private-key", "jwt", "email", "local-secret")

PLACEHOLDER = re.compile(
    r"^(?:[*xX#._\-\s]*|.*redact.*|.*<[^>]*>.*|.*\{\{.*\}\}.*|\$\{.*\}|%\w+%"
    r"|.*(?:dummy|fake|placeholder|changeme).*|your[_ -].*|(?:token|secret|password|string|test|example|null|none|true|false))$",
    re.I,
)
SCHEME = re.compile(r"^(?:bearer|basic|token|apikey|digest|oauth|sso-key)\s+", re.I)
COOKIE_ATTRS = {"path", "domain", "expires", "max-age", "samesite", "secure", "httponly", "version", "priority"}

HEADER_NAMES = r"authorization|proxy-authorization|cookie|set-cookie|x-api-key|x-auth-token|x-access-token|api-key"
KEY_NAMES = (
    r"(?:(?<![a-z])id|access|refresh)[_-]?token|[a-z_]*secret|password|passwd|api[_-]?key|x-amz-signature|signature"
)

# header, JSON (`"Authorization": ["v"]`, also escaped inside a string) or YAML (`authorization:\n  - v`)
HEADER_RX = re.compile(
    rf'(?P<q>\\*["\']?)(?P<name>{HEADER_NAMES})(?P=q)\s*:\s*(?:\[(?P<list>[^\]]*)\]|(?P<one>"(?:[^"\\]|\\.)*"|[^\n]*)'
    r"(?P<yaml>(?:\n[ \t]*-[ \t]+[^\n]*)*))",
    re.I,
)
STRING_RX = re.compile(r'"((?:[^"\\]|\\.)*)"')
# key: "value" in JSON (also escaped), key=value in a query string or form body
KEY_JSON_RX = re.compile(rf'(?P<k>{KEY_NAMES})\\*["\']\s*:\s*\\*"(?P<v>[^"\\]*)', re.I)
KEY_QUERY_RX = re.compile(rf"(?<![\w-])(?P<k>{KEY_NAMES})=(?P<v>[^&\"'\s\\;]*)", re.I)
PEM_RX = re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")
JWT_RX = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*")
EMAIL_RX = re.compile(r"(?<![\w.%+-])[\w.%+-]+@(?P<domain>[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
RESERVED_TLDS = {"test", "example", "invalid", "localhost"}
RESERVED_DOMAINS = {"example.com", "example.org", "example.net"}
FILE_TLDS = {"png", "jpg", "jpeg", "gif", "svg", "webp", "ico", "css", "js", "json", "html", "txt", "csv", "woff", "woff2"}
MIN_LOCAL_SECRET = 6


def is_redacted(value):
    value = SCHEME.sub("", value.strip()).strip("\"'\\ ")
    return bool(PLACEHOLDER.match(value))


def header_is_leak(name, value):
    if name.lower() in ("cookie", "set-cookie"):
        for part in value.split(";"):
            key, eq, val = part.strip().partition("=")
            if eq and key.strip().lower() not in COOKIE_ATTRS and not is_redacted(val):
                return True
        return False
    return not is_redacted(value)


def email_is_example(domain):
    domain = domain.lower()
    tld = domain.rsplit(".", 1)[-1]
    if tld in FILE_TLDS:
        return True
    return tld in RESERVED_TLDS or any(domain == d or domain.endswith("." + d) for d in RESERVED_DOMAINS)


def local_secrets(folder_path):
    """Literal values of `#` keys in the folder's data/config.json and secrets.json. Held in memory, never printed."""
    found = set()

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
            except (OSError, ValueError):
                pass
    return found


def scan_text(text, secrets=()):
    """Yield (offset, category) for every finding. Cheap substring checks first: cassettes can be megabytes."""
    low = text.lower()
    if any(h in low for h in ("authorization", "cookie", "api-key", "x-auth-token", "x-access-token")):
        for m in HEADER_RX.finditer(text):
            if m["list"] is not None:
                values = STRING_RX.findall(m["list"]) or [m["list"]]
            elif m["yaml"]:
                values = [v.strip().lstrip("-").strip() for v in (m["one"] + m["yaml"]).split("\n") if v.strip()]
            else:
                values = [m["one"].strip().strip('"')]
            if any(header_is_leak(m["name"], v) and v.strip() for v in values):
                yield m.start("name"), "auth-header"
    if any(k in low for k in ("token", "secret", "password", "passwd", "key", "signature")):
        for rx in (KEY_JSON_RX, KEY_QUERY_RX):
            for m in rx.finditer(text):
                if m["v"] and not is_redacted(m["v"]):
                    yield m.start("v"), "secret-key"
    if "-----BEGIN" in text:
        for m in PEM_RX.finditer(text):
            yield m.start(), "private-key"
    if "eyJ" in text:
        for m in JWT_RX.finditer(text):
            yield m.start(), "jwt"
    if "@" in text:
        for m in EMAIL_RX.finditer(text):
            if not email_is_example(m["domain"]):
                yield m.start(), "email"
    for secret in secrets:
        for variant in {secret, json.dumps(secret)[1:-1]}:
            start = text.find(variant)
            while start != -1:
                yield start, "local-secret"
                start = text.find(variant, start + len(variant))


def folder_files(folder_path):
    """Cassette and expected-output files of one component folder."""
    tests = folder_path / "tests"
    if not tests.is_dir():
        return []
    out = []
    for path in sorted(tests.rglob("*")):
        if not path.is_file():
            continue
        parts = path.relative_to(tests).parts
        in_cassettes = "cassettes" in parts[:-1]
        in_expected = len(parts) > 3 and parts[0] == "functional" and parts[2] == "expected"
        if in_cassettes or in_expected:
            out.append(path)
    return out


def load_allowlist(root):
    allowed = []
    for path in {Path(__file__).resolve().with_name("cassettes.allow"), root / "tools" / "cassettes.allow"}:
        if path.is_file():
            for raw in path.read_text().splitlines():
                line = raw.strip()
                if line and not line.startswith("#"):
                    glob, _, category = line.partition(" ")
                    allowed.append((glob, category.strip() or "*"))
    return allowed


def is_allowed(rel, category, allowed):
    return any(fnmatch.fnmatch(rel, g) and c in ("*", category) for g, c in allowed)


def run(folders, root, summary=False):
    """Scan the folders. Exit 0 clean, 1 findings."""
    allowed = load_allowlist(root)
    counts = Counter()  # (folder, category) -> number of findings
    scanned = 0
    for folder in folders:
        folder_path = root / "components" / folder
        secrets = local_secrets(folder_path)
        for path in folder_files(folder_path):
            try:
                data = path.read_bytes()
                if b"\0" in data:
                    continue
                text = data.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            scanned += 1
            rel = path.relative_to(root).as_posix()
            newlines = None
            seen = set()
            for offset, category in scan_text(text, secrets):
                if is_allowed(rel, category, allowed):
                    continue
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
    if total:
        print(
            f"cassettes FAILED: {total} finding(s) in {len({f for f, _ in counts})} folder(s), {scanned} file(s) scanned. "
            "Redact in the recorder's sanitizers and re-record, or ask a maintainer to allowlist it.",
            file=sys.stderr if summary else sys.stdout,
        )
        return 1
    print(f"cassettes OK: {len(folders)} folder(s), {scanned} file(s) scanned")
    return 0
