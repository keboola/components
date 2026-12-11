"""`tools/component metrics`: one data point of the repo's health, as flat JSON (one key per number).

Aggregates only: counts and averages, never a folder name, so the output may go anywhere. Static: no Docker, no
test run; the GitHub part reads names and counts through `gh`, never a secret value. A key is None when its source
could not answer (for example `gh` is missing); the other keys still count. A new metric is a new key: old points
simply do not have it. How each number is measured: docs/metrics.md.
"""

import ast
import datetime
import json
import re
import subprocess
import sys

import secret_sources

AUDIT_BANDS = ((90, "90-100"), (80, "80-89"), (70, "70-79"), (60, "60-69"), (50, "50-59"), (0, "lt50"))
LEVELS = ("d0", "d1", "d2", "d3")
SUFFICIENT_TESTS = 10  # a D1 folder with at least this many tests has "sufficient tests", as D2 and D3 always do
OLD_PYTHON = (3, 9)
OLD_PHP = (8, 1)
SEVERITIES = ("critical", "high", "medium", "low")
GITHUB_KEYS = ("dependabot_prs_open", "dependabot_prs_merged", *(f"dependabot_alerts_open_{s}" for s in SEVERITIES))
PY_TEST = re.compile(r"^\s*(?:async\s+)?def\s+test_\w*\s*\(", re.M)  # only for files Python 3 cannot parse
PHP_TEST = re.compile(r"^\s*(?:public\s+)?function\s+test\w*\s*\(", re.M)


def audit_metrics(rows):
    """Average audit score in % of the maximum (the maximum grows when a check is added) and folders per band."""
    out = {"audit_max": rows[0]["max"] if rows else None, "audit_avg_pct": None}
    out.update({f"audit_pct_{name}": 0 for _, name in AUDIT_BANDS})
    if not rows:
        return out
    pcts = [100 * r["score"] / r["max"] for r in rows]
    out["audit_avg_pct"] = round(sum(pcts) / len(pcts), 1)
    for pct in pcts:
        out[f"audit_pct_{next(name for low, name in AUDIT_BANDS if pct >= low)}"] += 1
    return out


def test_roots(folder_path):
    """tests/ of the folder and of each app in a multi-app folder (components/<app>/tests/)."""
    return [p for p in (folder_path / "tests", *sorted(folder_path.glob("components/*/tests"))) if p.is_dir()]


def test_count(folder_path):
    """Test functions plus datadir cases (a directory with an `expected/` child); a static census."""
    count = 0
    for root in test_roots(folder_path):
        for path in root.rglob("*"):
            if path.suffix == ".py" and path.is_file() and "cassettes" not in path.parts:
                count += python_tests(path.read_text(errors="ignore"))
            elif path.suffix == ".php" and path.is_file():
                count += len(PHP_TEST.findall(path.read_text(errors="ignore")))
            elif path.name == "expected" and path.is_dir():
                count += 1
    return count


def python_tests(source):
    """`test_*` functions Python would define; text inside a string is not a test. Legacy Python 2 source that Python 3
    cannot parse falls back to matching the lines."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return len(PY_TEST.findall(source))
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
    return sum(1 for node in ast.walk(tree) if isinstance(node, kinds) and node.name.startswith("test_"))


def has_cassettes(folder_path):
    """A `cassettes` directory with at least one file under a test root."""
    return any(
        any(f.is_file() for f in d.rglob("*")) for root in test_roots(folder_path) for d in root.rglob("cassettes")
    )


def is_template(folder_path):
    """`release: template`: a folder without code, which has no test level."""
    yml = folder_path / "component.yml"
    return yml.is_file() and re.search(r"^release:\s*template\s*$", yml.read_text(errors="ignore"), re.M) is not None


def test_level(tests, cassettes, platform):
    """D0-D3: the highest level the folder reaches (docs/metrics.md)."""
    if platform:
        return "d3"
    if cassettes:
        return "d2"
    return "d1" if tests else "d0"


def test_metrics(paths, platform_folders):
    """Folders per test confidence level (template folders apart); platform_folders is None when GitHub did not
    answer (every level unknown then)."""
    out = {f"tests_{level}": 0 for level in LEVELS}
    out["tests_sufficient"] = 0
    out["folders_template"] = 0
    for path in paths:
        if is_template(path):
            out["folders_template"] += 1
            continue
        count = test_count(path)
        level = test_level(count, has_cassettes(path), platform_folders is not None and path.name in platform_folders)
        out[f"tests_{level}"] += 1
        out["tests_sufficient"] += level in ("d2", "d3") or count >= SUFFICIENT_TESTS
    if platform_folders is None:  # a D3 folder would land in D0-D2, so every level is unknown, not only D3
        out.update(dict.fromkeys([*(f"tests_{level}" for level in LEVELS), "tests_sufficient"]))
    return out


def runtime(dockerfile_text):
    """(python version, php version) of the first image of each kind the Dockerfile names; None when it names none.
    A PHP tag with a major only (`php:7-cli`, `base-php56`) gives (major, 0) below 8 and None for 8 (8.0 or newer)."""
    py = re.search(r"python:(\d+)\.(\d+)", dockerfile_text)
    php = re.search(r"php:(\d+)(?:\.(\d+))?|base-php(\d)(\d)", dockerfile_text)
    php_ver = None
    if php and php.group(3):
        php_ver = (int(php.group(3)), int(php.group(4)))
    elif php and php.group(2):
        php_ver = (int(php.group(1)), int(php.group(2)))
    elif php and int(php.group(1)) < 8:
        php_ver = (int(php.group(1)), 0)
    return (tuple(map(int, py.groups())) if py else None), php_ver


def runtime_metrics(paths):
    """Folders whose Dockerfile names Python older than 3.9 or PHP older than 8.1."""
    old_py = old_php = 0
    for path in paths:
        dockerfile = path / "Dockerfile"
        py, php = runtime(dockerfile.read_text(errors="ignore")) if dockerfile.is_file() else (None, None)
        old_py += py is not None and py < OLD_PYTHON
        old_php += php is not None and php < OLD_PHP
    return {"old_python": old_py, "old_php": old_php}


def unreleased_lines(changelog_text):
    """Line numbers (1-based) of the entries under `## Unreleased`."""
    lines, inside = [], False
    for number, line in enumerate(changelog_text.split("\n"), 1):  # git numbers lines on \n only
        if line.startswith("## "):
            inside = re.match(r"\[?unreleased\]?(\s|$)", line[3:].strip().lower()) is not None
        elif inside and re.match(r"\s*[-*]\s+\S", line):
            lines.append(number)
    return lines


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)


def line_times(root, rel_path, numbers):
    """Commit time of each line; a line that is not committed yet counts as now."""
    ranges = [arg for n in numbers for arg in ("-L", f"{n},{n}")]
    res = _git(root, "blame", "--line-porcelain", *ranges, "--", rel_path)
    if res.returncode:
        return []
    return [int(m) for m in re.findall(r"^committer-time (\d+)$", res.stdout, re.M)]


def unreleased_metrics(root, paths, now):
    """Folders with entries under `## Unreleased`, how many entries, and the age of the oldest in days. The age is
    None in a shallow clone, where blame gives every line to the clone's first commit."""
    shallow = _git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true"
    folders = lines = 0
    oldest = None
    for path in paths:
        changelog = path / "CHANGELOG.md"
        numbers = unreleased_lines(changelog.read_text(errors="ignore")) if changelog.is_file() else []
        if not numbers:
            continue
        folders += 1
        lines += len(numbers)
        times = line_times(root, str(changelog.relative_to(root)), numbers) or [int(now.timestamp())]
        first = min(times)
        oldest = first if oldest is None else min(oldest, first)
    age = None if oldest is None or shallow else (int(now.timestamp()) - oldest) // 86400
    return {"unreleased_folders": folders, "unreleased_lines": lines, "unreleased_oldest_days": age}


def _gh_json(root, runner, *args, tries=3):
    for _ in range(tries):  # GitHub sometimes fails one call of many; a missing number leaves a gap in the chart
        res = runner(["gh", "api", *args], root)
        if res.returncode == 0:
            break
    else:
        # Neither the path nor gh's message: an environment name is a folder name, which must not leave a private
        # repository through a log.
        what = re.sub(r"environments/[^/?]+", "environments/<environment>", args[-1])
        sys.stderr.write(f"metrics: gh api {what} failed {tries} times; that number is null\n")
        return None
    try:
        return json.loads(res.stdout)
    except ValueError:
        return None


def _paged(root, runner, path, key=None):
    """All items of a paginated list (gh --paginate --slurp gives one list of pages), or None."""
    pages = _gh_json(root, runner, "--paginate", "--slurp", path)
    if pages is None:
        return None
    return [item for page in pages for item in (page[key] if key else page)]


def platform_folders(root, repo, runner):
    """Folders whose ci-<folder> environment has the platform test (variable KBC_TEST_PROJECT_CONFIGS set and secret
    KBC_STORAGE_TOKEN), as the test-image workflow needs to run it. Reads secret names only."""
    environments = _paged(root, runner, f"repos/{repo}/environments?per_page=100", "environments")
    if environments is None:
        return None
    found = set()
    for env in (e["name"] for e in environments if e["name"].startswith("ci-")):
        variables = _paged(root, runner, f"repos/{repo}/environments/{env}/variables?per_page=30", "variables")
        secrets = _paged(root, runner, f"repos/{repo}/environments/{env}/secrets?per_page=30", "secrets")
        if variables is None or secrets is None:
            return None
        configs = {v["name"]: v["value"] for v in variables}.get("KBC_TEST_PROJECT_CONFIGS", "")
        if configs.strip() and "KBC_STORAGE_TOKEN" in {s["name"] for s in secrets}:
            found.add(env[len("ci-") :])
    return found


def _search_count(root, runner, query):
    found = _gh_json(root, runner, "-X", "GET", "search/issues", "-f", f"q={query}", "-f", "per_page=1")
    return found["total_count"] if found else None


def github_metrics(root, repo, runner):
    """Dependabot pull requests and open Dependabot alerts by severity; None where GitHub did not answer."""
    if not repo:
        return dict.fromkeys(GITHUB_KEYS)
    base = f"repo:{repo} is:pr author:app/dependabot"
    out = {
        "dependabot_prs_open": _search_count(root, runner, f"{base} is:open"),
        "dependabot_prs_merged": _search_count(root, runner, f"{base} is:merged"),
    }
    alerts = _paged(root, runner, f"repos/{repo}/dependabot/alerts?state=open&per_page=100")
    for severity in SEVERITIES:
        out[f"dependabot_alerts_open_{severity}"] = None if alerts is None else sum(
            1 for a in alerts if a.get("security_advisory", {}).get("severity") == severity
        )
    return out


def measure(root, components, audit_rows, runner=secret_sources._run, now=None):
    """One data point of the folders in `components`; `audit_rows` as `tools/component audit` gives them."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    paths = sorted(p for p in components.iterdir() if p.is_dir())
    try:
        repo, why = secret_sources.repo_name(root, runner)
    except OSError as error:  # gh is not installed: the GitHub keys are null, the rest still counts
        repo, why = None, str(error)
    if not repo:
        sys.stderr.write(f"metrics: no GitHub repository ({why}); GitHub numbers are null\n")
    head = _git(root, "rev-parse", "HEAD").stdout.strip() or None
    point = {"date": now.date().isoformat(), "repo": repo, "commit": head, "folders": len(paths)}
    point.update(audit_metrics(audit_rows))
    point.update(test_metrics(paths, platform_folders(root, repo, runner) if repo else None))
    point.update(unreleased_metrics(root, paths, now))
    point.update(runtime_metrics(paths))
    point.update(github_metrics(root, repo, runner))
    return point
