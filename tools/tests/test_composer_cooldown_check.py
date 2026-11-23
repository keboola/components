"""Tests of the Composer cooldown check (tools/composer_cooldown_check.py). Run: uvx pytest tools/tests"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import composer_cooldown_check as ccc  # noqa: E402


def composer(cooldown):
    return {"require": {"php": "^8.2"}, "config": {"policy": {"cooldown": cooldown}}}


@pytest.mark.parametrize("period", ["7 days", "1 week", "2 weeks", "168 hours", "10080 minutes", 604800, " 8 days "])
def test_period_of_at_least_7_days_passes(period):
    assert ccc.check_config(composer({"period": period})) == []


@pytest.mark.parametrize("period", ["6 days", "24 hours", "1 day", 3600, 0])
def test_shorter_period_fails(period):
    assert ["shorter than 7 days" in p for p in ccc.check_config(composer({"period": period}))] == [True]


@pytest.mark.parametrize("period", [None, "", "next week", "7", "7 Days", "7days", True, "seven days"])
def test_unreadable_period_fails(period):
    assert ["is not a period" in p for p in ccc.check_config(composer({"period": period}))] == [True]


@pytest.mark.parametrize("data", [
    {},
    {"config": {}},
    {"config": {"policy": {}}},
    {"config": {"policy": {"cooldown": False}}},
    {"config": {"policy": {"advisories": {}}}},
])
def test_missing_cooldown_fails(data):
    assert ["no config.policy.cooldown" in p for p in ccc.check_config(data)] == [True]


def test_policy_false_fails():
    assert ["config.policy is false" in p for p in ccc.check_config({"config": {"policy": False}})] == [True]


def test_block_false_fails():
    problems = ccc.check_config(composer({"period": "7 days", "block": False}))
    assert ["block is false" in p for p in problems] == [True]


@pytest.mark.parametrize("ignore", [
    ["keboola/*"],
    {"keboola/*": "Our own packages"},
    {"keboola/php-component": {"constraint": "^10.0", "reason": "ours"}},
    [],
])
def test_keboola_ignore_passes(ignore):
    assert ccc.check_config(composer({"period": "7 days", "ignore": ignore})) == []


@pytest.mark.parametrize("ignore", [
    ["*"],
    ["symfony/*"],
    {"keboola/*": "ours", "guzzlehttp/guzzle": "trusted"},
    {"keboolaa/x": "typo-squat"},
    "keboola/*",
])
def test_other_ignore_fails(ignore):
    problems = ccc.check_config(composer({"period": "7 days", "ignore": ignore}))
    assert problems and all("only keboola/* may skip" in p for p in problems)


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    return tmp_path


def add_component(root, folder, data, lock=True):
    path = root / "components" / folder
    path.mkdir(parents=True)
    (path / "composer.json").write_text(json.dumps(data))
    if lock:
        (path / "composer.lock").write_text("{}")
        git(root, "add", str(path / "composer.lock"))


def test_folder_without_composer_json_is_skipped(repo, capsys):
    (repo / "components" / "ex-python").mkdir(parents=True)
    assert ccc.run(repo, ["ex-python"]) == 0
    assert "0 PHP components checked" in capsys.readouterr().err


def test_uncommitted_lock_fails(repo, capsys):
    add_component(repo, "ex-php", composer({"period": "7 days"}), lock=False)
    (repo / "components" / "ex-php" / "composer.lock").write_text("{}")
    assert ccc.run(repo, ["ex-php"]) == 1
    assert capsys.readouterr().out == "ex-php: composer.lock is not committed\n"


def test_run_reports_every_failing_component(repo, capsys):
    add_component(repo, "ex-good", composer({"period": "7 days", "ignore": {"keboola/*": "ours"}}))
    add_component(repo, "ex-bad", {"require": {}})
    (repo / "components" / "wr-broken").mkdir(parents=True)
    (repo / "components" / "wr-broken" / "composer.json").write_text("{")
    assert ccc.run(repo, ["ex-bad", "ex-good", "wr-broken"]) == 1
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert [line.split(":")[0] for line in lines] == ["ex-bad", "wr-broken", "wr-broken"]
    assert "not valid JSON" in lines[2]
    assert "3 PHP components checked, 2 failed" in captured.err
