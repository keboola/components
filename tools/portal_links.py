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
EXCEPTION = re.compile(r"^[A-Z][A-Z0-9]*-\d+\s+\S")  # an issue ID, then the reason

LINK = re.compile(
    r"https?://(?:www\.)?(github\.com|raw\.githubusercontent\.com|bitbucket\.org)/(keboola|kds_consulting_team)/"
    r"([\w.-]+)([^\s)\]\"'<>\\`|]*)",
    re.I,
)


def repo_path(host, rest):
    """The path inside the repo of a link to `main` ('' for the repo root), or None for another branch or form."""
    rest = rest.split("#", 1)[0].split("?", 1)[0]
    if rest in ("", "/"):
        return ""
    pattern = r"^/main(?:/(.*))?$" if host == "raw.githubusercontent.com" else r"^/(?:tree|blob)/main(?:/(.*))?$"
    m = re.match(pattern, rest)
    return None if m is None else unquote((m.group(1) or "").rstrip("/"))


def bad_links(prop, text, own_repo, public_exists, own_exists):
    """Messages for each link of `text` (the value of portal property `prop`) that breaks the rules.

    own_repo: name of the repo the check runs in ("components" in the public repo).
    public_exists / own_exists: path inside the public / own repo -> bool.
    """
    out = []
    for m in LINK.finditer(text):
        url = m.group(0).rstrip(".,;:")
        host, owner, repo = m.group(1).lower(), m.group(2).lower(), re.sub(r"\.git$", "", m.group(3).lower())
        rest = url[m.end(3) - m.start(0):]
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
                out.append(f"{prop}: {url} must point to branch main (/tree/main/... or /blob/main/...)")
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
