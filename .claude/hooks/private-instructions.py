#!/usr/bin/env python3
"""Claude Code SessionStart hook: give sessions here what sessions in keboola/components-private get.

The private repo holds the kit as public/ and adds its own agent instructions: its CLAUDE.md (with everything it
imports: AGENTS.md, the team guide, ...), its own skills and sub-agents, and the docs they link. For a person with
access to that repo, this hook brings all of it here:

- fetches the private repo, except components/ and public/, with the person's own GitHub access into
  ~/.cache/keboola-components/private (refreshed in the background every 12 hours);
- puts the private CLAUDE.md, with its imports expanded (imports into public/ skipped: the kit is this repo),
  into the session;
- links the private repo's own skills and sub-agents (entries of .claude/ and .agents/, .codex/ that are not links
  into public/) into this checkout as private-<name> (git-ignored).

Without access the fetch fails quietly and is retried once a day. Cloud sessions skip it: they reach only the
repositories attached to them.

Usage: run by .claude/settings.json.
       --refresh            update the cache now
       --measure <checkout> print the size of the expanded CLAUDE.md of a private checkout; exit 1 over the budget
PRIVATE_INSTRUCTIONS_URL (space-separated clone URLs) overrides the source, for tests.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = "keboola/components-private"
URLS = tuple(os.environ["PRIVATE_INSTRUCTIONS_URL"].split()) if os.environ.get("PRIVATE_INSTRUCTIONS_URL") else (
    f"https://github.com/{REPO}.git", f"git@github.com:{REPO}.git")
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "keboola-components" / "private"
DENIED = CACHE.with_name("private.denied")
SPARSE = ("/*", "!/components/", "!/public/")
ADAPTERS = (".claude/skills", ".claude/agents", ".agents/skills", ".codex/agents")
REFRESH_AFTER = 12 * 3600
RETRY_AFTER = 24 * 3600
LIMIT = 9500
IMPORT = re.compile(r"^@(\S+)\s*$")
QUIET = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never",
         "GIT_SSH_COMMAND": "ssh -oBatchMode=yes -oConnectTimeout=5"}


def git(*args: str, cwd: Path | None = None, timeout: int = 8) -> bool:
    try:
        r = subprocess.run(["git", *args], cwd=cwd, env=QUIET, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def rm(path: Path) -> None:
    subprocess.run(["rm", "-rf", str(path)])


def clone() -> bool:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_name("private.tmp")
    for url in URLS:
        rm(tmp)
        if git("clone", "--quiet", "--depth", "1", "--filter=blob:none", "--no-checkout", url, str(tmp), timeout=12) \
                and git("sparse-checkout", "set", "--no-cone", *SPARSE, cwd=tmp) and git("checkout", "--quiet", cwd=tmp):
            rm(CACHE)
            tmp.rename(CACHE)
            DENIED.unlink(missing_ok=True)
            return True
    rm(tmp)
    DENIED.write_text(time.strftime("%Y-%m-%dT%H:%M:%S\n"))
    return False


def refresh() -> None:
    if (CACHE / ".git").is_dir():
        if git("fetch", "--quiet", "--depth", "1", "origin", "HEAD", cwd=CACHE, timeout=30):
            git("reset", "--quiet", "--hard", "FETCH_HEAD", cwd=CACHE)
    else:
        clone()


def age(path: Path) -> float:
    return time.time() - path.stat().st_mtime if path.exists() else float("inf")


def ensure_cache() -> bool:
    if not (CACHE / ".git").is_dir():
        return age(DENIED) > RETRY_AFTER and clone()
    head = CACHE / ".git" / "FETCH_HEAD"
    if age(head if head.exists() else CACHE / ".git" / "HEAD") > REFRESH_AFTER:
        subprocess.Popen([sys.executable, __file__, "--refresh"], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def expand(path: Path, root: Path, depth: int = 0, seen: set[Path] | None = None) -> str:
    """The file with each whole-line `@path` import replaced by that file, as Claude Code loads it (4 hops)."""
    seen = seen if seen is not None else set()
    out = []
    for line in path.read_text(errors="replace").splitlines():
        m = IMPORT.match(line)
        if not m:
            out.append(line)
            continue
        target = (path.parent / m.group(1)).resolve()
        inside = target.is_relative_to(root.resolve()) and not target.is_relative_to((root / "public").resolve())
        if depth < 4 and inside and target.is_file() and target not in seen:
            seen.add(target)
            out.append(expand(target, root, depth + 1, seen))
    return "\n".join(out)


def own_adapters(root: Path) -> list[tuple[str, Path]]:
    """Skills and sub-agents the private repo defines itself: entries that are not links into public/."""
    found = []
    for rel in ADAPTERS:
        for entry in sorted((root / rel).glob("*")):
            if entry.is_symlink() and "public/" in os.readlink(entry):
                continue
            found.append((rel, entry))
    return found


def link_adapters(project: Path) -> None:
    for rel in ADAPTERS:
        here = project / rel
        if here.is_dir():
            for old in here.glob("private-*"):
                if old.is_symlink() and str(CACHE.resolve()) in str(Path(os.readlink(old)).resolve()):
                    old.unlink()
    for rel, entry in own_adapters(CACHE):
        here = project / rel
        link = here / f"private-{entry.name}"
        if here.is_dir() and not link.exists() and not link.is_symlink():
            link.symlink_to(entry.resolve(), target_is_directory=entry.is_dir())


def measure(checkout: Path) -> None:
    size = len(expand(checkout / "CLAUDE.md", checkout))
    print(f"private instructions: {size} of {LIMIT - 500} characters (CLAUDE.md with its imports, without public/)")
    if size > LIMIT - 500:
        sys.exit("over budget: Claude Code passes at most 10,000 characters from a hook; move detail into skills")


def main() -> None:
    if "--refresh" in sys.argv:
        refresh()
        return
    if "--measure" in sys.argv:
        measure(Path(sys.argv[sys.argv.index("--measure") + 1]))
        return
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true" or not ensure_cache():
        return
    if not (CACHE / "CLAUDE.md").is_file():
        return
    link_adapters(Path(os.environ.get("CLAUDE_PROJECT_DIR") or "."))
    context = (
        f"Private instructions of {REPO}, as its own sessions load them (its CLAUDE.md with imports, without the kit). "
        f"Its files are in {CACHE}; relative paths below resolve there; where they say public/, that is this repo. "
        "Its own skills and sub-agents are linked here as private-*. It is private: never copy it, or anything it "
        "names, into this repository, its PRs, issues or commits.\n\n" + expand(CACHE / "CLAUDE.md", CACHE)
    )
    if len(context) > LIMIT:
        context = context[: LIMIT - 200].rsplit("\n", 1)[0] + f"\n\n[Cut at the hook limit. Full text: {CACHE}]"
    json.dump({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}, sys.stdout)


if __name__ == "__main__":
    main()
