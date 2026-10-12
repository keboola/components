"""
Created on 12. 11. 2018

@author: esner
"""

import json
import os
from unittest import mock

import pytest
from freezegun import freeze_time
from keboola.component.exceptions import UserException

from component import Component

OAUTH_CREDENTIALS = {
    "id": "main",
    "appKey": "test-client-id",
    "#appSecret": "test-client-secret",
    "#data": json.dumps({"refresh_token": "test-refresh-token"}),
}


def _write_datadir(tmp_path, config_data: dict) -> str:
    """Create a minimal KBC data dir containing the given config.json."""
    (tmp_path / "out" / "files").mkdir(parents=True)
    (tmp_path / "in" / "files").mkdir(parents=True)
    (tmp_path / "config.json").write_text(json.dumps(config_data), encoding="utf-8")
    return str(tmp_path)


@freeze_time("2010-10-10")
@mock.patch.dict(os.environ, {"KBC_DATADIR": "./non-existing-dir"})
def test_run_no_cfg_fails():
    with pytest.raises(ValueError):
        comp = Component()
        comp.run()


def test_missing_oauth_authorization_raises_user_exception(tmp_path):
    """A config with no OAuth authorization used to crash with
    `AttributeError: 'NoneType' object has no attribute 'data'` (exit code 2 —
    an opaque internal error). It must now fail as a UserException (exit 1)
    telling the user to authorize the extractor.
    """
    datadir = _write_datadir(tmp_path, {"parameters": {"settings": {"file_path": "*"}}})

    with mock.patch.dict(os.environ, {"KBC_DATADIR": datadir}):
        with pytest.raises(UserException, match="not authorized"):
            Component()


def test_present_oauth_authorization_is_read_unchanged(tmp_path):
    """Happy path guard: when the authorization is present, the credentials are
    read exactly as before the missing-authorization guard was added.
    """
    datadir = _write_datadir(
        tmp_path,
        {
            "parameters": {"settings": {"file_path": "*"}},
            "authorization": {"oauth_api": {"credentials": OAUTH_CREDENTIALS}},
        },
    )

    with mock.patch.dict(os.environ, {"KBC_DATADIR": datadir}):
        comp = Component()

    assert comp.refresh_token == "test-refresh-token"
    assert comp.client_id == "test-client-id"
    assert comp.client_secret == "test-client-secret"


def test_list_libraries_sync_action_does_not_need_row_settings(tmp_path):
    """Regression guard for the `listLibraries` sync action.

    Sync actions run against the root configuration, which has no `settings`
    section, and they never call `_init_configuration()`. `include_subfolders`
    is a row setting, so reading it inside `_get_client` broke the Document
    Library dropdown for every SharePoint configuration.
    """
    datadir = _write_datadir(
        tmp_path,
        {
            "action": "listLibraries",
            "parameters": {"account": {"tenant_id": "tenant", "site_url": "https://example.invalid/sites/x"}},
            "authorization": {"oauth_api": {"credentials": OAUTH_CREDENTIALS}},
        },
    )

    # Only the HTTP client is mocked: the real `_get_client` must run, because that
    # is where the row setting was being read from a configuration that has none.
    with mock.patch.dict(os.environ, {"KBC_DATADIR": datadir}):
        comp = Component()
        fake_client = mock.MagicMock()
        fake_client.refresh_token = "test-refresh-token"
        fake_client.get_document_libraries.return_value = [
            {"name": "Documents", "webUrl": "https://example.invalid/sites/x/Shared%20Documents"},
        ]
        with mock.patch("component.OneDriveClient", return_value=fake_client) as client_cls:
            libraries = comp.list_sharepoint_libraries()

    assert [library.value for library in libraries] == ["Shared Documents"]
    # The sync action has no row settings, so it must fall back to the legacy default.
    assert client_cls.call_args.kwargs["include_subfolders"] is True


def test_run_forwards_include_subfolders_to_the_client(tmp_path):
    """Guards the production wiring end to end: a config that disables the option
    must reach OneDriveClient with include_subfolders=False."""
    datadir = _write_datadir(
        tmp_path,
        {
            "parameters": {
                "account": {},
                "destination": {},
                "settings": {"file_path": "reports/rates/forecast.xlsx", "include_subfolders": False},
            },
            "authorization": {"oauth_api": {"credentials": OAUTH_CREDENTIALS}},
        },
    )

    with mock.patch.dict(os.environ, {"KBC_DATADIR": datadir}):
        comp = Component()
        fake_client = mock.MagicMock()
        fake_client.refresh_token = "test-refresh-token"
        fake_client.downloaded_files = []
        fake_client.freshest_file_timestamp = None
        with mock.patch("component.OneDriveClient", return_value=fake_client) as client_cls:
            comp.run()

    assert client_cls.call_args.kwargs["include_subfolders"] is False


def test_run_defaults_include_subfolders_to_true(tmp_path):
    """A configuration saved before the option existed must still recurse."""
    datadir = _write_datadir(
        tmp_path,
        {
            "parameters": {
                "account": {},
                "destination": {},
                "settings": {"file_path": "reports/rates/forecast.xlsx"},
            },
            "authorization": {"oauth_api": {"credentials": OAUTH_CREDENTIALS}},
        },
    )

    with mock.patch.dict(os.environ, {"KBC_DATADIR": datadir}):
        comp = Component()
        fake_client = mock.MagicMock()
        fake_client.refresh_token = "test-refresh-token"
        fake_client.downloaded_files = []
        fake_client.freshest_file_timestamp = None
        with mock.patch("component.OneDriveClient", return_value=fake_client) as client_cls:
            comp.run()

    assert client_cls.call_args.kwargs["include_subfolders"] is True


def test_client_errors_are_reported_as_user_exceptions(tmp_path):
    """A OneDriveClientException from the download must surface as a UserException
    (exit 1, shown to the user) and not as an internal crash. This is the contract
    the 'Include subfolders' conflict guard relies on to explain itself."""
    from client.client import OneDriveClientException

    datadir = _write_datadir(
        tmp_path,
        {
            "parameters": {
                "account": {},
                "destination": {},
                "settings": {"file_path": "db_exports/2022_*/*.csv", "include_subfolders": False},
            },
            "authorization": {"oauth_api": {"credentials": OAUTH_CREDENTIALS}},
        },
    )

    with mock.patch.dict(os.environ, {"KBC_DATADIR": datadir}):
        comp = Component()
        fake_client = mock.MagicMock()
        fake_client.refresh_token = "test-refresh-token"
        fake_client.download_files.side_effect = OneDriveClientException("cannot match anything")
        with mock.patch("component.OneDriveClient", return_value=fake_client):
            with pytest.raises(UserException, match="cannot match anything"):
                comp.run()
