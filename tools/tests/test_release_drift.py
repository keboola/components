"""Tests of the drift check between the live Developer Portal tags and the versions on `main` (tools/release,
`drift`). Run: uvx pytest tools/tests
"""

import http.client
import importlib.machinery
import importlib.util
import json
import urllib.error
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]


def release_tool(components):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.COMPONENTS = components
    return module


class FakePortal:
    """Live tags by app id; an app missing here is hidden (404). A tag given as an int is that HTTP status instead."""

    def __init__(self, tags, user="", vendor=""):
        self.tags = tags
        self.asked = []
        self.user, self.vendor, self.token = user, vendor, "token" if user else ""

    def app_response(self, vendor, app_id):
        self.asked.append(app_id)
        if app_id not in self.tags:
            return 404, None
        if isinstance(self.tags[app_id], int):
            return self.tags[app_id], None
        return 200, {"id": app_id, "repository": {"tag": self.tags[app_id]}}


def folder(root, name, version, apps, release="image"):
    (root / name).mkdir()
    lines = [f'version: "{version}"', f"release: {release}", "apps:"]
    for app in apps:
        lines.append(f"  - id: {app['id']}")
        for key in ("vendor", "publish", "version", "imageFrom"):
            if key in app:
                lines.append(f"    {key}: {app[key]}")
    (root / name / "component.yml").write_text("\n".join(lines) + "\n")


def app(app_id, vendor="keboola", **extra):
    return {"id": app_id, "vendor": vendor, "publish": "true", **extra}


def test_reports_only_apps_whose_live_tag_differs(tmp_path):
    folder(tmp_path, "ex-same", "1.2.0", [app("keboola.ex-same")])
    folder(tmp_path, "ex-behind", "1.3.0", [app("keboola.ex-behind")])
    folder(tmp_path, "ex-ahead", "1.0.0", [app("keboola.ex-ahead")])
    portal = FakePortal({"keboola.ex-same": "1.2.0", "keboola.ex-behind": "1.2.9", "keboola.ex-ahead": "1.1.0"})
    drifted, unreadable, checked = release_tool(tmp_path).drift("keboola", portal)
    assert drifted == [("ex-ahead", "keboola.ex-ahead", "1.0.0", "1.1.0"),
                       ("ex-behind", "keboola.ex-behind", "1.3.0", "1.2.9")]
    assert unreadable == [] and checked == 3


def test_a_v_prefix_is_not_a_difference_but_a_dev_tag_is(tmp_path):
    folder(tmp_path, "ex-v", "2.0.1", [app("keboola.ex-v")])
    folder(tmp_path, "ex-dev", "2.0.1", [app("keboola.ex-dev")])
    folder(tmp_path, "ex-latest", "2.0.1", [app("keboola.ex-latest")])
    folder(tmp_path, "ex-empty", "2.0.1", [app("keboola.ex-empty")])
    portal = FakePortal({"keboola.ex-v": "v2.0.1", "keboola.ex-dev": "2.0.1-dev", "keboola.ex-latest": "latest",
                         "keboola.ex-empty": ""})
    drifted, _, _ = release_tool(tmp_path).drift("keboola", portal)
    assert [row[1] for row in drifted] == ["keboola.ex-dev", "keboola.ex-empty", "keboola.ex-latest"]


def test_skips_unpublished_apps_templates_and_other_vendors(tmp_path):
    folder(tmp_path, "ex-mixed", "1.0.0", [app("keboola.ex-mixed"), app("keboola.ex-old", publish="false"),
                                           app("kds-team.ex-other", vendor="kds-team")])
    folder(tmp_path, "tpl-x", "1.0.0", [app("keboola.tpl-x")], release="template")
    portal = FakePortal({"keboola.ex-mixed": "1.0.0"})
    drifted, unreadable, checked = release_tool(tmp_path).drift("keboola", portal)
    assert (drifted, unreadable, checked) == ([], [], 1)
    assert portal.asked == ["keboola.ex-mixed"]


def test_image_from_apps_and_own_app_versions_compare_with_their_own_version(tmp_path):
    folder(tmp_path, "ex-shared", "1.4.0", [app("keboola.ex-shared"),
                                            app("keboola.ex-shared-sp", imageFrom="keboola.ex-shared"),
                                            app("keboola.ex-shared-own", version="0.9.0")])
    portal = FakePortal({"keboola.ex-shared": "1.4.0", "keboola.ex-shared-sp": "1.3.0",
                         "keboola.ex-shared-own": "0.9.0"})
    drifted, _, checked = release_tool(tmp_path).drift("keboola", portal)
    assert drifted == [("ex-shared", "keboola.ex-shared-sp", "1.4.0", "1.3.0")] and checked == 3


def test_an_app_that_cannot_be_read_is_listed_apart(tmp_path):
    folder(tmp_path, "ex-hidden", "1.0.0", [app("keboola.ex-hidden")])
    drifted, unreadable, checked = release_tool(tmp_path).drift("keboola", FakePortal({}))
    assert (drifted, unreadable, checked) == ([], [("ex-hidden", "keboola.ex-hidden")], 1)


def test_report_has_a_table_and_the_unreadable_apps(tmp_path):
    report = release_tool(tmp_path).drift_report(
        "keboola", [("ex-a", "keboola.ex-a", "1.1.0", "1.0.0"), ("ex-b", "keboola.ex-b", "1.0.0", "")],
        [("ex-c", "keboola.ex-c")], 3)
    assert "3 published apps checked, 2 differ, 1 could not be read." in report
    assert "| ex-a | keboola.ex-a | 1.1.0 | 1.0.0 |" in report
    assert "| ex-b | keboola.ex-b | 1.0.0 | (none) |" in report
    assert "- ex-c: keboola.ex-c" in report


@pytest.mark.parametrize("tags, code", [({"keboola.ex-a": "1.0.0"}, 0), ({"keboola.ex-a": "0.9.0"}, 1), ({}, 1)])
def test_exit_code(tmp_path, monkeypatch, capsys, tags, code):
    folder(tmp_path, "ex-a", "1.0.0", [app("keboola.ex-a")])
    tool = release_tool(tmp_path)
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal(tags))
    assert tool.cmd_drift(type("Args", (), {"vendor": "keboola"})()) == code
    assert "### Developer Portal drift: keboola" in capsys.readouterr().out


class BrokenPortal:
    """Raises what urllib, json or http.client raise when the portal does not answer properly."""

    user = vendor = token = ""

    def __init__(self, error):
        self.error = error

    def app_response(self, vendor, app_id):
        raise self.error


FAILURES = [
    urllib.error.URLError(ConnectionRefusedError(61, "Connection refused")),
    TimeoutError("timed out"),
    json.JSONDecodeError("Expecting value", "<html>maintenance</html>", 0),
    http.client.IncompleteRead(b"{"),
]


@pytest.mark.parametrize("error", FAILURES, ids=["refused", "timeout", "not-json", "incomplete-read"])
def test_a_portal_that_does_not_answer_properly_means_the_check_did_not_run(tmp_path, monkeypatch, capsys, error):
    folder(tmp_path, "ex-a", "1.0.0", [app("keboola.ex-a")])
    tool = release_tool(tmp_path)
    monkeypatch.setattr(tool, "Portal", lambda: BrokenPortal(error))
    with pytest.raises(SystemExit) as exit_info:
        tool.cmd_drift(type("Args", (), {"vendor": "keboola"})())
    assert exit_info.value.code == 2
    assert "drift not checked" in capsys.readouterr().err


def test_a_portal_unreachable_already_at_login_means_the_check_did_not_run(tmp_path, monkeypatch):
    folder(tmp_path, "ex-a", "1.0.0", [app("keboola.ex-a")])
    tool = release_tool(tmp_path)

    def login_fails():
        raise FAILURES[0]

    monkeypatch.setattr(tool, "Portal", login_fails)
    with pytest.raises(SystemExit) as exit_info:
        tool.cmd_drift(type("Args", (), {"vendor": "keboola"})())
    assert exit_info.value.code == 2


@pytest.mark.parametrize("status", [500, 503, 401, 429, 200])
def test_an_error_status_means_the_check_did_not_run_but_hidden_apps_are_listed(tmp_path, monkeypatch, capsys, status):
    folder(tmp_path, "ex-hidden", "1.0.0", [app("keboola.ex-hidden")])
    folder(tmp_path, "ex-z", "1.0.0", [app("keboola.ex-z")])
    tool = release_tool(tmp_path)
    # ex-hidden is 404 (listed as not read); ex-z answers with an error status, or 200 without a JSON object
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal({"keboola.ex-z": status}))
    with pytest.raises(SystemExit) as exit_info:
        tool.cmd_drift(type("Args", (), {"vendor": "keboola"})())
    assert exit_info.value.code == 2
    assert f"HTTP {status} for keboola.ex-z" in capsys.readouterr().err


def test_a_403_is_a_hidden_app_like_404(tmp_path):
    folder(tmp_path, "ex-a", "1.0.0", [app("keboola.ex-a")])
    drifted, unreadable, _ = release_tool(tmp_path).drift("keboola", FakePortal({"keboola.ex-a": 403}))
    assert (drifted, unreadable) == ([], [("ex-a", "keboola.ex-a")])


def test_no_apps_of_the_vendor_means_the_check_did_not_run(tmp_path, monkeypatch):
    folder(tmp_path, "ex-a", "1.0.0", [app("keboola.ex-a")])
    tool = release_tool(tmp_path)
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal({}))
    with pytest.raises(SystemExit) as exit_info:
        tool.cmd_drift(type("Args", (), {"vendor": "kbc"})())
    assert exit_info.value.code == 2


@pytest.mark.parametrize(
    "user, vendor, said",
    [("keboola+ci", "keboola", "vendor keboola"), ("someone@example.com", "someone@example.com", "another account")],
)
def test_credentials_of_another_vendor_mean_the_check_did_not_run(tmp_path, monkeypatch, capsys, user, vendor, said):
    folder(tmp_path, "ex-a", "1.0.0", [app("kds-team.ex-a", vendor="kds-team")])
    tool = release_tool(tmp_path)
    portal = FakePortal({"kds-team.ex-a": "1.0.0"}, user=user, vendor=vendor)
    monkeypatch.setattr(tool, "Portal", lambda: portal)
    with pytest.raises(SystemExit) as exit_info:
        tool.cmd_drift(type("Args", (), {"vendor": "kds-team"})())
    err = capsys.readouterr().err
    assert exit_info.value.code == 2 and portal.asked == []  # no fallback to the public API
    assert f"credentials are for {said}, not for vendor kds-team" in err and "example.com" not in err


@pytest.mark.parametrize("user, vendor", [("kds-team+ci", "kds-team"), ("", "")], ids=["own-vendor", "no-login"])
def test_the_vendors_own_login_and_no_login_still_run(tmp_path, monkeypatch, user, vendor):
    folder(tmp_path, "ex-a", "1.0.0", [app("kds-team.ex-a", vendor="kds-team")])
    tool = release_tool(tmp_path)
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal({"kds-team.ex-a": "1.0.0"}, user=user, vendor=vendor))
    assert tool.cmd_drift(type("Args", (), {"vendor": "kds-team"})()) == 0
