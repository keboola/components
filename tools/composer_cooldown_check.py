"""Check that every PHP component holds new dependency versions back for at least 7 days.

A hijacked package version is usually found and pulled within days. Composer's cooldown policy (Composer 2.11+,
`config.policy.cooldown` in composer.json) makes `composer update` skip versions younger than the period, so such a
version does not reach composer.lock, and `composer install` in the image installs only what the lock holds.

A component is PHP when its folder has a composer.json. It passes when:
  - composer.lock is committed (without it every image build resolves the newest versions again)
  - config.policy is not false and config.policy.cooldown.period is at least 7 days
    ("7 days", "1 week", ... or an integer number of seconds)
  - config.policy.cooldown.block is not false
  - config.policy.cooldown.ignore names only keboola/* packages (our own releases need no waiting)

Required composer.json part:
  {"config": {"policy": {"cooldown": {"period": "7 days", "ignore": {"keboola/*": "Our own packages"}}}}}

Usage: python3 tools/composer_cooldown_check.py [<folder> ...]   (no folder: every component)
Output: one `<folder>: <problem>` line per problem; exit 1 when there is any.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

MIN_SECONDS = 7 * 24 * 3600
UNIT_SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 7 * 86400}
PERIOD = re.compile(r"^\s*(\d+)\s+(second|minute|hour|day|week)s?\s*$")
ALLOWED_IGNORE = re.compile(r"^keboola/")
EXAMPLE = '"config": {"policy": {"cooldown": {"period": "7 days", "ignore": {"keboola/*": "Our own packages"}}}}'


def period_seconds(value):
    """Seconds of a cooldown period, or None when Composer would not read it as a period."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        match = PERIOD.match(value)
        if match:
            return int(match.group(1)) * UNIT_SECONDS[match.group(2)]
    return None


def ignored_packages(ignore):
    """Package names (or wildcards) of an ignore list in any of Composer's forms: a list or a map by name."""
    if isinstance(ignore, list):
        return [str(item) for item in ignore]
    if isinstance(ignore, dict):
        return list(ignore)
    return [repr(ignore)]


def check_config(composer):
    """Problems of one parsed composer.json."""
    config = composer.get("config") if isinstance(composer, dict) else None
    policy = config.get("policy") if isinstance(config, dict) else None
    if policy is False:
        return ["config.policy is false, which turns off every policy including the cooldown"]
    cooldown = policy.get("cooldown") if isinstance(policy, dict) else None
    if not isinstance(cooldown, dict):
        return [f"no config.policy.cooldown; add {EXAMPLE}"]

    problems = []
    seconds = period_seconds(cooldown.get("period"))
    if seconds is None:
        problems.append(f"config.policy.cooldown.period {json.dumps(cooldown.get('period'))} is not a period"
                        ' like "7 days"')
    elif seconds < MIN_SECONDS:
        problems.append(f"config.policy.cooldown.period {json.dumps(cooldown['period'])} is shorter than 7 days")
    if cooldown.get("block") is False:
        problems.append("config.policy.cooldown.block is false, so young versions are not held back")
    for name in ignored_packages(cooldown.get("ignore", [])):
        if not ALLOWED_IGNORE.match(name):
            problems.append(f"config.policy.cooldown.ignore exempts {name}; only keboola/* may skip the cooldown")
    return problems


def is_committed(root, path):
    result = subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", str(path)],
                            check=False, capture_output=True)
    return result.returncode == 0


def check_folder(root, folder):
    """Problems of one component folder (empty for a folder without composer.json)."""
    path = root / "components" / folder
    composer_json = path / "composer.json"
    if not composer_json.is_file():
        return []
    problems = []
    if not is_committed(root, path / "composer.lock"):
        problems.append("composer.lock is not committed")
    try:
        composer = json.loads(composer_json.read_text())
    except ValueError as error:
        return problems + [f"composer.json is not valid JSON: {error}"]
    return problems + check_config(composer)


def run(root, folders):
    failed = 0
    checked = 0
    for folder in folders:
        if not (root / "components" / folder / "composer.json").is_file():
            continue
        checked += 1
        problems = check_folder(root, folder)
        failed += bool(problems)
        for problem in problems:
            print(f"{folder}: {problem}")
    print(f"{checked} PHP components checked, {failed} failed", file=sys.stderr)
    return 1 if failed else 0


def main(argv):
    root = Path(__file__).resolve().parents[1]
    folders = argv or sorted(p.name for p in (root / "components").iterdir() if p.is_dir())
    return run(root, folders)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
