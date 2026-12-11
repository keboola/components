"""Tests of `tools/component metrics` (tools/metrics.py).
Run: uvx pytest tools/tests

No test calls the real `gh`: a fake runner answers. Folder names are synthetic.
"""

import datetime
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import metrics  # noqa: E402

NOW = datetime.datetime(2026, 12, 10, 12, 0, tzinfo=datetime.timezone.utc)


def answer(returncode=0, payload=None):
    return SimpleNamespace(returncode=returncode, stdout=json.dumps(payload).encode(), stderr=b"HTTP 500")


def fake_gh(routes):
    """routes: {substring of the call: payload}; the first match answers, an unmatched call fails."""

    def run(cmd, cwd, stdin=None):
        call = " ".join(cmd)
        for part, payload in routes.items():
            if part in call:
                return answer(payload=payload)
        return answer(returncode=1)

    return run


def write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def with_tests(folder, count):
    write(folder / "tests" / "test_x.py", "".join(f"def test_{i}():\n    pass\n" for i in range(count)))


# ---------------------------------------------------------------- audit


def test_audit_average_is_percent_of_max_and_bands_count_folders():
    rows = [{"score": 27, "max": 30}, {"score": 15, "max": 30}, {"score": 30, "max": 30}]
    out = metrics.audit_metrics(rows)
    assert out["audit_max"] == 30
    assert out["audit_avg_pct"] == 80.0
    assert out["audit_pct_90-100"] == 2
    assert out["audit_pct_lt50"] == 0
    assert out["audit_pct_50-59"] == 1


# ---------------------------------------------------------------- test confidence


def test_test_count_adds_test_functions_and_datadir_cases(tmp_path):
    write(tmp_path / "tests" / "test_a.py", "def test_one():\n    pass\n\nasync def test_two():\n    pass\ndef helper(): pass\n")
    write(tmp_path / "tests" / "phpunit" / "XTest.php", "public function testA(): void {}\nfunction testB() {}\n")
    (tmp_path / "tests" / "functional" / "case-1" / "expected").mkdir(parents=True)
    (tmp_path / "tests" / "functional" / "case-2" / "expected").mkdir(parents=True)
    (tmp_path / "tests" / "functional" / "__pycache__").mkdir()
    (tmp_path / "tests" / "php-case" / "expected").mkdir(parents=True)  # PHP datadir case right in tests/
    assert metrics.test_count(tmp_path) == 7


def test_a_test_inside_a_string_is_no_test_and_python_2_still_counts():
    assert metrics.python_tests('"""\ndef test_off():\n    pass\n"""\nclass T:\n    def test_on(self):\n        pass\n') == 1
    assert metrics.python_tests("print 'py2'\ndef test_old():\n    pass\n") == 1


def test_apps_of_a_multi_app_folder_count_their_tests_and_cassettes(tmp_path):
    with_tests(tmp_path / "components" / "ex-app", 2)
    write(tmp_path / "components" / "wr-app" / "tests" / "case" / "cassettes" / "requests.json", "{}")
    assert metrics.test_count(tmp_path) == 2
    assert metrics.has_cassettes(tmp_path)


def test_an_empty_cassettes_directory_is_no_recording(tmp_path):
    (tmp_path / "tests" / "cassettes").mkdir(parents=True)
    assert not metrics.has_cassettes(tmp_path)


def test_each_folder_gets_its_highest_level_and_sufficient_tests_follow_the_rule(tmp_path):
    none = tmp_path / "ex-none"
    none.mkdir()
    few, many, vcr, platform = (tmp_path / name for name in ("ex-few", "ex-many", "ex-vcr", "ex-platform"))
    with_tests(few, 2)
    with_tests(many, metrics.SUFFICIENT_TESTS)
    write(vcr / "tests" / "functional" / "case" / "cassettes" / "requests.json", "{}")
    platform.mkdir()
    template = tmp_path / "ex-template"
    write(template / "component.yml", "vendor: keboola\nrelease: template\n")
    out = metrics.test_metrics([none, few, many, vcr, platform, template], {"ex-platform"})
    assert out == {"tests_d0": 1, "tests_d1": 2, "tests_d2": 1, "tests_d3": 1, "tests_sufficient": 3,
                   "folders_template": 1}


def test_without_github_answer_every_level_is_unknown_not_shifted(tmp_path):
    folder = tmp_path / "ex-platform"
    with_tests(folder, 1)
    out = metrics.test_metrics([folder], None)
    assert all(out[key] is None for key in ("tests_d0", "tests_d1", "tests_d2", "tests_d3", "tests_sufficient"))
    assert out["folders_template"] == 0


def test_platform_test_needs_configs_and_the_storage_token():
    routes = {
        "environments?per_page": [{"environments": [{"name": "ci-ex-a"}, {"name": "ci-ex-b"}, {"name": "ci-ex-c"},
                                                    {"name": "production"}]}],
        "ci-ex-a/variables": [{"variables": [{"name": "OTHER", "value": "x"}]},
                              {"variables": [{"name": "KBC_TEST_PROJECT_CONFIGS", "value": "123 456"}]}],
        "ci-ex-a/secrets": [{"secrets": [{"name": "API_KEY"}]}, {"secrets": [{"name": "KBC_STORAGE_TOKEN"}]}],
        "ci-ex-b/variables": [{"variables": [{"name": "KBC_TEST_PROJECT_CONFIGS", "value": " "}]}],
        "ci-ex-b/secrets": [{"secrets": [{"name": "KBC_STORAGE_TOKEN"}]}],
        "ci-ex-c/variables": [{"variables": [{"name": "KBC_TEST_PROJECT_CONFIGS", "value": "789"}]}],
        "ci-ex-c/secrets": [{"secrets": [{"name": "API_KEY"}]}],
    }
    assert metrics.platform_folders(Path("."), "acme/widgets", fake_gh(routes)) == {"ex-a"}


def test_platform_lookup_that_fails_is_unknown():
    routes = {"environments?per_page": [{"environments": [{"name": "ci-ex-a"}]}]}
    assert metrics.platform_folders(Path("."), "acme/widgets", fake_gh(routes)) is None


def test_a_failed_lookup_logs_no_folder_name(capsys):
    routes = {"environments?per_page": [{"environments": [{"name": "ci-ex-secret-folder"}]}]}
    assert metrics.platform_folders(Path("."), "acme/widgets", fake_gh(routes)) is None
    err = capsys.readouterr().err
    assert "failed" in err and "secret-folder" not in err


# ---------------------------------------------------------------- runtimes


def test_runtime_reads_minor_and_major_only_image_tags():
    assert metrics.runtime("FROM python:3.8-slim\n") == ((3, 8), None)
    assert metrics.runtime("FROM php:7.4-cli\n") == (None, (7, 4))
    assert metrics.runtime("FROM php:7-cli-buster\n") == (None, (7, 0))
    assert metrics.runtime("FROM keboola/base-php56\n") == (None, (5, 6))
    assert metrics.runtime("FROM php:8-cli\n") == (None, None)  # 8.0 or newer: unknown, not counted as old
    assert metrics.runtime("FROM ubuntu:24.04\n") == (None, None)


def test_old_runtimes_count_only_found_versions_below_the_limit(tmp_path):
    images = {"a": "python:3.8", "b": "python:3.9", "c": "python:latest", "d": "php:7-cli", "e": "php:8.1-cli"}
    for name, image in images.items():
        write(tmp_path / name / "Dockerfile", f"FROM {image}\n")
    (tmp_path / "f").mkdir()
    assert metrics.runtime_metrics(sorted(tmp_path.iterdir())) == {"old_python": 1, "old_php": 1}


# ---------------------------------------------------------------- unreleased


def test_unreleased_line_numbers_follow_git_not_unicode_line_breaks():
    assert metrics.unreleased_lines("## Unreleased\n- a \u2028 b\n- c\n") == [2, 3]


def test_unreleased_lines_are_the_entries_of_that_section_only():
    text = "# Changelog\n\n## Unreleased\n\n- fix one\n  continued\n* fix two\n\n## 1.0.0\n\n- released\n"
    assert metrics.unreleased_lines(text) == [5, 7]
    assert metrics.unreleased_lines("# Changelog\n\n## [Unreleased]\n- a\n") == [4]
    assert metrics.unreleased_lines("## [Unreleased] - some branch\n- a\n## Unreleasedish\n- b\n") == [2]
    assert metrics.unreleased_lines("# Changelog\n\n## Unreleased\n\n## 1.0.0\n- a\n") == []


def git(root, *args, date=None):
    env = {"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                   env={"PATH": "/usr/bin:/bin", "HOME": str(root), **env})


def test_unreleased_age_is_the_commit_time_of_the_oldest_entry(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "a@example.com")
    git(tmp_path, "config", "user.name", "A")
    old = write(tmp_path / "components" / "ex-a" / "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\n- old fix\n")
    write(tmp_path / "components" / "ex-b" / "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\n## 1.0.0\n- x\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "old", date="2026-12-01T12:00:00Z")
    old.write_text(old.read_text() + "- new fix, not committed yet\n")
    paths = sorted((tmp_path / "components").iterdir())
    out = metrics.unreleased_metrics(tmp_path, paths, NOW)
    assert out == {"unreleased_folders": 1, "unreleased_lines": 2, "unreleased_oldest_days": 9}


def test_unreleased_age_is_unknown_in_a_shallow_clone(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "-q")
    git(source, "config", "user.email", "a@example.com")
    git(source, "config", "user.name", "A")
    write(source / "components" / "ex-a" / "CHANGELOG.md", "## Unreleased\n- fix\n")
    git(source, "add", ".")
    git(source, "commit", "-qm", "old", date="2026-12-01T12:00:00Z")
    write(source / "README.md", "x\n")
    git(source, "add", ".")
    git(source, "commit", "-qm", "new")
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{source}", "shallow")
    out = metrics.unreleased_metrics(tmp_path / "shallow", [tmp_path / "shallow" / "components" / "ex-a"], NOW)
    assert out["unreleased_lines"] == 1
    assert out["unreleased_oldest_days"] is None


# ---------------------------------------------------------------- GitHub


def test_github_counts_dependabot_prs_and_open_alerts_by_severity():
    alerts = [{"security_advisory": {"severity": s}} for s in ("critical", "high", "high", "low")]
    routes = {"is:open": {"total_count": 93}, "is:merged": {"total_count": 4}, "dependabot/alerts": [alerts[:3], alerts[3:]]}
    out = metrics.github_metrics(Path("."), "acme/widgets", fake_gh(routes))
    assert out == {"dependabot_prs_open": 93, "dependabot_prs_merged": 4, "dependabot_alerts_open_critical": 1,
                   "dependabot_alerts_open_high": 2, "dependabot_alerts_open_medium": 0,
                   "dependabot_alerts_open_low": 1}


def test_without_a_repository_every_github_number_is_unknown():
    out = metrics.github_metrics(Path("."), None, fake_gh({}))
    assert out and all(value is None for value in out.values())


# ---------------------------------------------------------------- the point


def test_the_point_holds_no_folder_name(tmp_path):
    git(tmp_path, "init", "-q")
    components = tmp_path / "components"
    with_tests(components / "ex-secret-customer-thing", 3)
    write(components / "ex-secret-customer-thing" / "CHANGELOG.md", "## Unreleased\n- fix\n")
    routes = {"nameWithOwner": {"nameWithOwner": "acme/widgets"}, "environments?per_page": [{"environments": []}],
              "search/issues": {"total_count": 0}, "dependabot/alerts": [[]]}
    write(components / "ex-secret-customer-thing" / "Dockerfile", "FROM python:3.8\n")
    rows = [{"folder": "ex-secret-customer-thing", "score": 20, "max": 30}]
    point = metrics.measure(tmp_path, components, rows, runner=fake_gh(routes), now=NOW)
    assert "secret-customer" not in json.dumps(point)
    numbers = {k: v for k, v in point.items() if k not in ("date", "repo", "commit")}
    assert all(v is None or isinstance(v, (int, float)) for v in numbers.values()), numbers
    assert point["old_python"] == 1
    assert point["date"] == "2026-12-10"
    assert point["folders"] == 1
    assert point["tests_d1"] == 1
    assert point["tests_d3"] == 0


def test_without_gh_installed_the_point_still_comes_with_github_numbers_null(tmp_path):
    git(tmp_path, "init", "-q")
    with_tests(tmp_path / "components" / "ex-a", 1)

    def no_gh(cmd, cwd, stdin=None):
        raise FileNotFoundError("gh")

    point = metrics.measure(tmp_path, tmp_path / "components", [{"score": 1, "max": 2}], runner=no_gh, now=NOW)
    assert point["repo"] is None
    assert point["folders"] == 1
    assert point["tests_d1"] is None  # no platform lookup: every level unknown
    assert point["unreleased_lines"] == 0
    assert all(point[key] is None for key in metrics.GITHUB_KEYS)
