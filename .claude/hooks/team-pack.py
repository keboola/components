#!/usr/bin/env python3
"""Claude Code SessionStart hook: load the team pack of keboola/components-private into this session.

The Component Factory keeps team knowledge that must not be public (where to test, secrets, telemetry, contacts,
L1 support) in `team/` of keboola/components-private: a guide, `team/TEAM.md`, and skills, `team/skills/<name>/`.
This hook fetches `team/` and `docs/` with the person's own GitHub access into a cache in their home folder, puts the guide
into the session and links the skills into this checkout as `team-<name>`. Without access the fetch fails quietly
and nothing happens; it is retried at most once a day. Cloud sessions skip it: they reach only attached repos.

Usage: run by .claude/settings.json; `python3 .claude/hooks/team-pack.py --refresh` updates the cache now.
TEAM_PACK_URL (space-separated clone URLs) overrides the source, for tests.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = "keboola/components-private"
URLS = tuple(os.environ["TEAM_PACK_URL"].split()) if os.environ.get("TEAM_PACK_URL") else (
    f"https://github.com/{REPO}.git", f"git@github.com:{REPO}.git")
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "keboola-components" / "team-pack"
DENIED = CACHE.with_name("team-pack.denied")
REFRESH_AFTER = 12 * 3600
RETRY_AFTER = 24 * 3600
LIMIT = 9500
QUIET = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never",
         "GIT_SSH_COMMAND": "ssh -oBatchMode=yes -oConnectTimeout=5"}


def git(*args: str, cwd: Path | None = None, timeout: int = 8) -> bool:
    try:
        r = subprocess.run(["git", *args], cwd=cwd, env=QUIET, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def clone() -> bool:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    for url in URLS:
        tmp = CACHE.with_name("team-pack.tmp")
        subprocess.run(["rm", "-rf", str(tmp)])
        if git("clone", "--quiet", "--depth", "1", "--filter=blob:none", "--sparse", url, str(tmp), timeout=12) and git(
            "sparse-checkout", "set", "--no-cone", "/team/", "/docs/", cwd=tmp
        ):
            subprocess.run(["rm", "-rf", str(CACHE)])
            tmp.rename(CACHE)
            DENIED.unlink(missing_ok=True)
            return True
        subprocess.run(["rm", "-rf", str(tmp)])
    DENIED.write_text(time.strftime("%Y-%m-%dT%H:%M:%S\n"))
    return False


def refresh() -> None:
    if (CACHE / ".git").is_dir():
        if git("fetch", "--quiet", "--depth", "1", "origin", "main", cwd=CACHE, timeout=30):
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


def link_skills(project: Path) -> None:
    skills = sorted(p.parent for p in (CACHE / "team" / "skills").glob("*/SKILL.md"))
    for tool_dir in (project / ".claude" / "skills", project / ".agents" / "skills"):
        if not tool_dir.is_dir():
            continue
        for old in tool_dir.glob("team-*"):
            if old.is_symlink() and str(CACHE) in os.readlink(old):
                old.unlink()
        for skill in skills:
            link = tool_dir / f"team-{skill.name}"
            if not link.exists() and not link.is_symlink():
                link.symlink_to(skill, target_is_directory=True)


def main() -> None:
    if "--refresh" in sys.argv:
        refresh()
        return
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true" or not ensure_cache():
        return
    guide = CACHE / "team" / "TEAM.md"
    if not guide.is_file():
        return
    link_skills(Path(os.environ.get("CLAUDE_PROJECT_DIR") or "."))
    context = (
        f"Team pack of the Component Factory, from {REPO}: team/TEAM.md below; relative links resolve in "
        f"{CACHE / 'team'}; team skills are linked as team-*. It is private: never copy it, or anything it names, "
        "into this repository, its PRs, issues or commits.\n\n"
        + guide.read_text()
    )
    if len(context) > LIMIT:
        context = context[: LIMIT - 200].rsplit("\n", 1)[0] + f"\n\n[Cut at the hook limit. Full text: {guide}]"
    json.dump({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}, sys.stdout)


if __name__ == "__main__":
    main()
