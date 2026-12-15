"""Run the component with a temporary data dir and a faked HTTP client that returns Meta-shaped errors."""

import json
import os
from pathlib import Path
from unittest import mock

import pytest
from keboola.component.exceptions import UserException
from requests import HTTPError, Response

from component import Component

DENIED_TOKEN_SECRET = "secret-token-value"


def meta_error(code: int, message: str, status: int = 400, subcode: int | None = None) -> HTTPError:
    error = {"message": message, "type": "OAuthException", "code": code}
    if subcode is not None:
        error["error_subcode"] = subcode
    response = Response()
    response.status_code = status
    response._content = json.dumps({"error": error}).encode()
    return HTTPError(
        f"{status} Client Error: Bad Request for url: https://graph.facebook.com/v23.0/x?access_token={DENIED_TOKEN_SECRET}",
        response=response,
    )


class FakeHttp:
    """Answers by (endpoint, token). A handler may be a dict (response) or an HTTPError (raised)."""

    def __init__(self, routes: dict):
        self.routes = routes
        self.calls = []

    def _answer(self, endpoint_path, token):
        self.calls.append((endpoint_path, token))
        for (path_part, tok), result in self.routes.items():
            if path_part in endpoint_path and tok in (None, token):
                if isinstance(result, Exception):
                    raise result
                return result
        raise AssertionError(f"unexpected request {endpoint_path} {token}")

    def get(self, endpoint_path, params=None, **kwargs):
        return self._answer(endpoint_path, (params or {}).get("access_token"))

    def post(self, endpoint_path, json=None, **kwargs):
        return self._answer(endpoint_path, (json or {}).get("access_token"))


def run_component(tmp_path: Path, monkeypatch, queries: list, accounts: list[str], routes: dict, fail: bool | None):
    params = {
        "bucket-id": "in.c-test",
        "accounts": {a: {"id": a, "name": f"Account {a}"} for a in accounts},
        "queries": queries,
    }
    if fail is not None:
        params["fail-on-missing-permissions"] = fail
    config = {
        "parameters": params,
        "authorization": {
            "oauth_api": {
                "credentials": {
                    "appKey": "k",
                    "appSecret": "s",
                    "#data": json.dumps({"access_token": "user-token"}),
                }
            }
        },
    }
    (tmp_path / "out" / "tables").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config.json").write_text(json.dumps(config))
    with mock.patch.dict(os.environ, {"KBC_DATADIR": str(tmp_path)}):
        comp = Component()
        comp.client.client = FakeHttp(routes)
        comp.run()
    return comp


def sync_query(fields="id,name", ids=""):
    return {"id": 1, "type": "nested-query", "name": "q", "query": {"fields": fields, "ids": ids}}


def async_query():
    return {
        "id": 2,
        "type": "async-insights-query",
        "name": "aq",
        "query": {"fields": "insights.level(ad){ad_id,spend}"},
    }


def output_files(tmp_path: Path) -> list[str]:
    out = tmp_path / "out" / "tables"
    return sorted(p.name for p in out.glob("*")) if out.exists() else []


SYNC_ROUTES = {
    ("/1", None): {"id": "1", "name": "One"},
    ("/2", None): meta_error(190, "Error validating access token: the session is invalid"),
}


def test_on_one_of_two_denied_fails_and_names_account(tmp_path, monkeypatch):
    with pytest.raises(UserException) as exc:
        run_component(tmp_path, monkeypatch, [sync_query()], ["1", "2"], SYNC_ROUTES, fail=True)
    message = str(exc.value)
    assert "- 2: code 190" in message
    assert "- 1:" not in message
    assert DENIED_TOKEN_SECRET not in message
    # data of the readable account is still written before the job fails
    assert output_files(tmp_path)


def test_off_same_input_succeeds_with_same_files(tmp_path, monkeypatch):
    run_component(tmp_path, monkeypatch, [sync_query()], ["1", "2"], SYNC_ROUTES, fail=None)
    files_default = output_files(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    run_component(other, monkeypatch, [sync_query()], ["1", "2"], SYNC_ROUTES, fail=False)
    assert files_default == output_files(other)
    assert files_default


def test_on_page_token_denied_but_user_token_works(tmp_path, monkeypatch):
    routes = {
        ("me/accounts", None): {"data": [{"id": "1", "access_token": "page-token"}]},
        ("/1", "page-token"): meta_error(190, "page token invalid"),
        ("/1", "user-token"): {"id": "1", "username": "one"},
    }
    comp = run_component(tmp_path, monkeypatch, [sync_query("id,username")], ["1"], routes, fail=True)
    assert comp.client.authorization_errors() == {}
    assert output_files(tmp_path)


def test_on_user_token_denied_after_other_page_token_error(tmp_path, monkeypatch):
    routes = {
        ("me/accounts", None): {"data": [{"id": "1", "access_token": "page-token"}]},
        ("/1", "page-token"): meta_error(100, "Invalid parameter"),
        ("/1", "user-token"): meta_error(200, "Requires pages_read_engagement permission"),
    }
    with pytest.raises(UserException) as exc:
        run_component(tmp_path, monkeypatch, [sync_query("id,username")], ["1"], routes, fail=True)
    assert "- 1: code 200" in str(exc.value)


def test_on_denied_query_counts_when_a_later_query_has_the_same_id(tmp_path, monkeypatch):
    class DeniedOnce(FakeHttp):
        def _answer(self, endpoint_path, token):
            super()._answer(endpoint_path, token)
            if len(self.calls) == 1:
                raise meta_error(200, "Requires ads_read permission")
            return {"id": "1", "name": "One"}

    monkeypatch.setitem(globals(), "FakeHttp", DeniedOnce)
    with pytest.raises(UserException) as exc:
        run_component(tmp_path, monkeypatch, [sync_query(), sync_query()], ["1"], {("/1", None): {}}, fail=True)
    assert "- 1: code 200" in str(exc.value)


def test_on_denied_async_report_fails(tmp_path, monkeypatch):
    routes = {
        ("act_1/insights", None): {"report_run_id": "r1"},
        ("act_2/insights", None): meta_error(200, "Requires ads_read permission"),
        ("/r1", None): {"async_percent_completion": 100, "async_status": "Job Completed"},
        ("/r1/insights", None): {"data": [{"ad_id": "9", "spend": "1", "account_id": "1"}]},
    }
    with pytest.raises(UserException) as exc:
        run_component(tmp_path, monkeypatch, [async_query()], ["1", "2"], routes, fail=True)
    assert "- 2: code 200" in str(exc.value)
    assert "- 1:" not in str(exc.value)


def test_on_denied_async_poll_fails(tmp_path, monkeypatch):
    routes = {
        ("act_1/insights", None): {"report_run_id": "r1"},
        ("/r1", None): meta_error(190, "token expired"),
    }
    with pytest.raises(UserException) as exc:
        run_component(tmp_path, monkeypatch, [async_query()], ["1"], routes, fail=True)
    assert "- 1: code 190" in str(exc.value)


def test_on_object_not_found_counts_as_denied(tmp_path, monkeypatch):
    routes = {
        ("/1", None): meta_error(
            100,
            "Object with ID '1' does not exist, cannot be loaded due to missing permissions, "
            "or does not support this operation",
            subcode=33,
        ),
    }
    with pytest.raises(UserException) as exc:
        run_component(tmp_path, monkeypatch, [sync_query()], ["1"], routes, fail=True)
    assert "- 1:" in str(exc.value)


def test_on_not_enough_viewers_is_not_a_failure(tmp_path, monkeypatch):
    routes = {("/1", None): meta_error(10, "(#10) Not enough viewers for the media to show insights")}
    comp = run_component(tmp_path, monkeypatch, [sync_query()], ["1"], routes, fail=True)
    assert comp.client.authorization_errors() == {}


def test_on_unrelated_error_is_not_a_permission_failure(tmp_path, monkeypatch):
    routes = {("/1", None): meta_error(100, "Invalid parameter")}
    comp = run_component(tmp_path, monkeypatch, [sync_query()], ["1"], routes, fail=True)
    assert comp.client.authorization_errors() == {}


FAKE_TOKEN = "EAABmadeUpTokenValue123456789"


def test_token_in_api_message_never_reaches_exception_or_logs(tmp_path, monkeypatch, caplog):
    routes = {
        ("/1", None): meta_error(190, f"Malformed access token {FAKE_TOKEN}"),
        ("/2", None): meta_error(200, f"Permission denied for {FAKE_TOKEN}"),
    }
    with caplog.at_level("DEBUG"), pytest.raises(UserException) as exc:
        run_component(tmp_path, monkeypatch, [sync_query()], ["1", "2"], routes, fail=True)
    assert "- 1: code 190" in str(exc.value)
    assert "- 2: code 200" in str(exc.value)
    assert FAKE_TOKEN not in str(exc.value)
    assert exc.value.__cause__ is None and exc.value.__context__ is None
    assert FAKE_TOKEN not in caplog.text
