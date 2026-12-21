"""Links in the files a publish copies to the Developer Portal must lead where customers can open current code.

The old repo of each component is archived since its move into this repo, so a link there shows old code. A link to
github.com/keboola/*, raw.githubusercontent.com/keboola/* or bitbucket.org/kds_consulting_team/* must go to:
- this public repo, `main`, a path that exists;
- one of ACTIVE_REPOS (still maintained outside the monorepo);
- the private repo the check runs in, a path that exists, and only as `sourceCodeUrl`: customers cannot open it,
  but the team can.
Pure functions: `tools/release links-check` and `ci-check` read the files and pass the path checks in.
Rules and the exception key: docs/developer-portal.md#links.
"""

import re
from urllib.parse import unquote

PUBLIC_REPO = "components"
ACTIVE_REPOS = {"kbc-ui-templates", "php-csvmap"}
EXCEPTION_KEY = "portal_links_exception"
EXCEPTION = re.compile(r"^[A-Z][A-Z0-9]*-\d+ +\w")  # an issue ID, then the reason in words
TRAILING = ".,;:*_~!?}"  # punctuation and markdown emphasis after a link in a sentence

LINK = re.compile(
    r"https?://(?:www\.)?(github\.com|raw\.githubusercontent\.com|bitbucket\.org)/(keboola|kds_consulting_team)/"
    r"([\w.-]+)([^\s)\]\"'<>\\`|]*)",
    re.I,
)


def repo_path(host, rest):
    """The path inside the repo of a file or folder link ('' for the repo root, None for a branch other than `main`
    or a `..` segment); other GitHub pages (issues, pull requests, releases) count as the repo root."""
    rest = rest.split("#", 1)[0].split("?", 1)[0]
    if host == "raw.githubusercontent.com":
        m = re.match(r"^/main(?:/(.*))?$", rest)
    elif re.match(r"^/(?:tree|blob)/", rest):
        m = re.match(r"^/(?:tree|blob)/main(?:/(.*))?$", rest)
    else:
        return ""
    path = None if m is None else unquote((m.group(1) or "").rstrip("/"))
    return None if path is None or ".." in path.split("/") else path


def exception_value(component_yml):
    """The value of the top-level exception key in a component.yml text (quotes and a ` #` comment removed), or None.
    One parser for `ci-check` and the audit, so both read the same value."""
    m = re.search(rf"^{EXCEPTION_KEY}:[ \t]*(.*)$", component_yml, re.M)
    if m is None:
        return None
    value = m.group(1).strip()
    if value and value[0] in "\"'":
        end = value.find(value[0], 1)
        return value[1:end] if end > 0 else value[1:]
    return value.split(" #", 1)[0].strip()


def bad_links(prop, text, own_repo, public_exists, own_exists):
    """Messages for each link of `text` (the value of portal property `prop`) that breaks the rules.

    own_repo: name of the repo the check runs in ("components" in the public repo).
    public_exists / own_exists: path inside the public / own repo -> bool.
    """
    out = []
    for m in LINK.finditer(text):
        url = m.group(0).rstrip(TRAILING)
        host, owner = m.group(1).lower(), m.group(2).lower()
        head_len = m.start(3) - m.start(0)
        repo_raw = url[head_len:].split("/", 1)[0].split("#", 1)[0].split("?", 1)[0]
        repo = re.sub(r"\.git$", "", repo_raw.lower())
        rest = url[head_len + len(repo_raw):]
        if owner == "kds_consulting_team":
            out.append(f"{prop}: {url} is an archived Bitbucket repo; link the folder in keboola/{PUBLIC_REPO}")
            continue
        if repo in ACTIVE_REPOS:
            continue
        if repo == PUBLIC_REPO or repo == own_repo:
            path = repo_path(host, rest)
            exists = public_exists if repo == PUBLIC_REPO else own_exists
            if repo != PUBLIC_REPO and prop != "sourceCodeUrl":
                out.append(f"{prop}: {url} is in a private repo customers cannot open; only sourceCodeUrl may link it")
            elif path is None:
                out.append(f"{prop}: {url} must point to branch main (/tree/main/... or /blob/main/...), "
                           f"without `..`")
            elif not exists(path):
                out.append(f"{prop}: {url} points to {path or 'the repo root'}, which does not exist on this branch")
            continue
        out.append(f"{prop}: {url} is an old repo, archived since the move; link the folder in keboola/{PUBLIC_REPO} "
                   f"(a repo still maintained goes to ACTIVE_REPOS in tools/portal_links.py)")
    return out


def exception_error(value):
    """A message when the exception value has no issue ID and reason, else None."""
    if not EXCEPTION.match(value or ""):
        return f"{EXCEPTION_KEY} must start with an issue ID and say why, e.g. \"CFTL-123 old repo until the move\""
    return None
