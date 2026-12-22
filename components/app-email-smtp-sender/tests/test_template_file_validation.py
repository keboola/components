"""
Regression tests for template file validation and Storage API downloads.

Covers:
- run() with message_body_source="from_template_file" reads the input-mapped
  template directly and never writes into data/in/files/
- Manifest-less copy in data/in/files/ sorted before manifested file reproduces
  the keboola.component TypeError; after the fix run() never creates that copy
- Sync action validate_plaintext_template downloads into a temporary directory
  (never data/in/files/) and cleans it up afterward
- Sync action _download_table_from_storage_api exports into a temporary directory
  (never data/in/files/)
"""

import csv
import glob
import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from keboola.component.sync_actions import MessageType

from component import (
    VALID_PLAINTEXT_TEMPLATE_MESSAGE,
    VALID_PLAINTEXT_TEMPLATE_NO_PLACEHOLDERS_MESSAGE,
    Component,
)


def _write_run_datadir(
    tmp_path: Path,
    *,
    action: str = "run",
    template_content: str = "<html><body>Monthly Gross & Net Sales</body></html>",
    create_input_files: bool = True,
) -> Path:
    """Create a complete KBC data directory matching the customer configuration."""
    data_dir = tmp_path / "data"
    files_in = data_dir / "in" / "files"
    tables_in = data_dir / "in" / "tables"
    tables_out = data_dir / "out" / "tables"
    files_in.mkdir(parents=True)
    tables_in.mkdir(parents=True)
    tables_out.mkdir(parents=True)

    if create_input_files:
        template_file = files_in / "123_gross_net_sales.html"
        template_file.write_text(template_content, encoding="utf-8")
        manifest_file = files_in / "123_gross_net_sales.html.manifest"
        manifest_file.write_text(
            json.dumps(
                {
                    "id": 123,
                    "name": "gross_net_sales.html",
                    "created": "2026-12-01T10:00:00+0000",
                    "tags": ["configurationId: 12345"],
                }
            ),
            encoding="utf-8",
        )

    csv_file = tables_in / "EMAIL_DETAILS_GROSS_NET_SALES.csv"
    csv_file.write_text("EMAIL\nrecipient@example.com\n", encoding="utf-8")

    config = {
        "action": action,
        "parameters": {
            "dry_run": True,
            "continue_on_error": False,
            "send_to_all_recipients": False,
            "configuration_type": "advanced",
            "connection_config": {
                "use_oauth": False,
                "creds_config": {
                    "server_host": "smtp.example.com",
                    "server_port": 587,
                    "connection_protocol": "TLS",
                    "sender_email_address": "sender@example.com",
                    "#sender_password": "secret",
                    "without_login": False,
                    "proxy_server_config": {},
                },
                "oauth_config": {},
            },
            "basic_options": {},
            "advanced_options": {
                "email_data_table_name": "EMAIL_DETAILS_GROSS_NET_SALES.csv",
                "recipient_email_address_column": "EMAIL",
                "subject_config": {
                    "subject_source": "from_template_definition",
                    "subject_template_definition": "Monthly Sales Report",
                },
                "message_body_config": {
                    "message_body_source": "from_template_file",
                    "plaintext_template_filename": "gross_net_sales.html",
                    "use_html_template": True,
                    "html_template_filename": "gross_net_sales.html",
                },
                "attachments_config": {
                    "attachments_source": "all_input_files",
                },
                "include_attachments": True,
            },
        },
        "storage": {
            "input": {
                "files": [
                    {
                        "source": {"tags": [{"name": "configurationId: 12345"}]},
                        "limit": 1,
                    }
                ],
                "tables": [
                    {
                        "source": "in.c-sales.EMAIL_DETAILS_GROSS_NET_SALES",
                        "destination": "EMAIL_DETAILS_GROSS_NET_SALES.csv",
                    }
                ],
            }
        },
    }
    (data_dir / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return data_dir


def _make_mock_storage_client(template_content: str) -> tuple[MagicMock, list[str]]:
    """Return a mock StorageClient whose files.download writes like kbcstorage."""
    download_dirs: list[str] = []
    storage_client = MagicMock()
    storage_client.files.list.return_value = [{"id": 123, "name": "gross_net_sales.html"}]

    def _fake_download(file_id, local_path):
        download_dirs.append(local_path)
        os.makedirs(local_path, exist_ok=True)
        dest = os.path.join(local_path, "gross_net_sales.html")
        Path(dest).write_text(template_content, encoding="utf-8")
        return dest

    storage_client.files.download.side_effect = _fake_download
    return storage_client, download_dirs


class TestRunTemplateFileValidation:
    """Tests that run() with from_template_file never writes into data/in/files/."""

    def test_run_from_template_file_does_not_write_to_data_in_files(self, tmp_path, monkeypatch):
        template_content = "<html><body>Monthly Gross & Net Sales</body></html>"
        data_dir = _write_run_datadir(tmp_path, template_content=template_content)
        monkeypatch.setenv("KBC_DATADIR", str(data_dir))
        monkeypatch.setenv("KBC_URL", "https://connection.keboola.com")
        monkeypatch.setenv("KBC_TOKEN", "dummy-token")

        storage_client, download_dirs = _make_mock_storage_client(template_content)
        files_in = data_dir / "in" / "files"
        initial_entries = set(os.listdir(files_in))

        with (
            patch("component.StorageClient", return_value=storage_client),
            patch("component.SMTPClient") as mock_smtp_cls,
        ):
            mock_smtp = mock_smtp_cls.return_value
            mock_smtp.disable_attachments = False
            mock_smtp.build_email.return_value = {
                "To": "recipient@example.com",
                "Cc": None,
                "Bcc": None,
                "From": "sender@example.com",
                "Subject": "Monthly Sales Report",
            }
            comp = Component()
            comp.run()

        assert set(os.listdir(files_in)) == initial_entries
        assert download_dirs == []
        storage_client.files.download.assert_not_called()

        results_path = data_dir / "out" / "tables" / "results.csv"
        with open(results_path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 1
        assert rows[0]["status"] == "OK"
        assert rows[0]["plaintext_message_body"] == template_content
        assert rows[0]["html_message_body"] == template_content

    def test_run_from_template_file_with_bad_file_order_does_not_crash(self, tmp_path, monkeypatch):
        """Force manifest-less files to be returned before manifested files by glob.

        On the unfixed code, validate_config() downloads a manifest-less
        data/in/files/gross_net_sales.html; glob then returns it first and
        keboola.component raises:
          TypeError: '>' not supported between instances of 'datetime.datetime' and 'NoneType'
        After the fix, run() never creates that file and finishes cleanly.
        """
        template_content = "<html><body>Monthly Gross & Net Sales</body></html>"
        data_dir = _write_run_datadir(tmp_path, template_content=template_content)
        monkeypatch.setenv("KBC_DATADIR", str(data_dir))
        monkeypatch.setenv("KBC_URL", "https://connection.keboola.com")
        monkeypatch.setenv("KBC_TOKEN", "dummy-token")

        storage_client, _ = _make_mock_storage_client(template_content)
        files_in = data_dir / "in" / "files"
        real_glob = glob.glob

        def _manifestless_first_glob(*args, **kwargs):
            paths = real_glob(*args, **kwargs)
            return sorted(paths, key=lambda p: (os.path.exists(p + ".manifest"), p))

        with (
            patch("keboola.component.interface.glob.glob", side_effect=_manifestless_first_glob),
            patch("component.StorageClient", return_value=storage_client),
            patch("component.SMTPClient") as mock_smtp_cls,
        ):
            mock_smtp = mock_smtp_cls.return_value
            mock_smtp.disable_attachments = False
            mock_smtp.build_email.return_value = {
                "To": "recipient@example.com",
                "Cc": None,
                "Bcc": None,
                "From": "sender@example.com",
                "Subject": "Monthly Sales Report",
            }
            comp = Component()
            comp.run()

        assert not (files_in / "gross_net_sales.html").exists()
        assert set(os.listdir(files_in)) == {
            "123_gross_net_sales.html",
            "123_gross_net_sales.html.manifest",
        }

    def test_manifestless_copy_in_bad_order_reproduces_library_typeerror(self, tmp_path, monkeypatch):
        """Directly proves that a manifest-less copy sorted first triggers the library TypeError."""
        data_dir = _write_run_datadir(tmp_path)
        files_in = data_dir / "in" / "files"
        (files_in / "gross_net_sales.html").write_text("copy without manifest", encoding="utf-8")

        monkeypatch.setenv("KBC_DATADIR", str(data_dir))
        real_glob = glob.glob

        def _manifestless_first_glob(*args, **kwargs):
            paths = real_glob(*args, **kwargs)
            return sorted(paths, key=lambda p: (os.path.exists(p + ".manifest"), p))

        comp = Component()
        with patch("keboola.component.interface.glob.glob", side_effect=_manifestless_first_glob):
            with pytest.raises(
                TypeError,
                match=r"'>' not supported between instances of 'datetime\.datetime' and 'NoneType'",
            ):
                comp.get_input_file_definitions_grouped_by_name()

    def test_resolve_input_template_path_prefers_exact_match_over_suffix(self, tmp_path, monkeypatch):
        data_dir = _write_run_datadir(tmp_path)
        monkeypatch.setenv("KBC_DATADIR", str(data_dir))
        comp = Component()

        suffix_file = MagicMock(name="monthly-report.txt", full_path="/data/in/files/1_monthly-report.txt")
        suffix_file.name = "monthly-report.txt"
        exact_file = MagicMock(name="report.txt", full_path="/data/in/files/2_report.txt")
        exact_file.name = "report.txt"

        in_files_by_name = {
            "monthly-report.txt": [suffix_file],
            "report.txt": [exact_file],
        }
        assert comp._resolve_input_template_path("report.txt", in_files_by_name) == "/data/in/files/2_report.txt"


class TestSyncActionTempDirDownloads:
    """Tests that sync actions download to temporary directories, never data/in/files/."""

    def test_validate_plaintext_template_downloads_to_temp_dir(self, tmp_path, monkeypatch):
        template_content = "<html><body>Hello {{EMAIL}}</body></html>"
        data_dir = _write_run_datadir(
            tmp_path,
            action="validate_plaintext_template",
            template_content=template_content,
            create_input_files=False,
        )
        monkeypatch.setenv("KBC_DATADIR", str(data_dir))
        monkeypatch.setenv("KBC_URL", "https://connection.keboola.com")
        monkeypatch.setenv("KBC_TOKEN", "dummy-token")

        storage_client, download_dirs = _make_mock_storage_client(template_content)
        files_in = data_dir / "in" / "files"

        with (
            patch("component.StorageClient", return_value=storage_client),
            patch.object(Component, "_load_table_columns", return_value=["EMAIL"]),
        ):
            comp = Component()
            result = comp.validate_plaintext_template_()

        assert result.type == MessageType.SUCCESS
        assert result.message == VALID_PLAINTEXT_TEMPLATE_MESSAGE
        assert len(download_dirs) == 1
        assert Path(download_dirs[0]).resolve() != files_in.resolve()
        assert not Path(download_dirs[0]).is_relative_to(data_dir / "in")
        assert not Path(download_dirs[0]).exists()
        assert os.listdir(files_in) == []

    def test_validate_plaintext_template_no_placeholders_downloads_to_temp_dir(self, tmp_path, monkeypatch):
        template_content = "<html><body>Monthly Gross & Net Sales</body></html>"
        data_dir = _write_run_datadir(
            tmp_path,
            action="validate_plaintext_template",
            template_content=template_content,
            create_input_files=False,
        )
        monkeypatch.setenv("KBC_DATADIR", str(data_dir))
        monkeypatch.setenv("KBC_URL", "https://connection.keboola.com")
        monkeypatch.setenv("KBC_TOKEN", "dummy-token")

        storage_client, download_dirs = _make_mock_storage_client(template_content)
        files_in = data_dir / "in" / "files"

        with patch("component.StorageClient", return_value=storage_client):
            comp = Component()
            result = comp.validate_plaintext_template_()

        assert result.type == MessageType.SUCCESS
        assert result.message == VALID_PLAINTEXT_TEMPLATE_NO_PLACEHOLDERS_MESSAGE
        assert len(download_dirs) == 1
        assert not Path(download_dirs[0]).is_relative_to(data_dir / "in")
        assert not Path(download_dirs[0]).exists()
        assert os.listdir(files_in) == []

    def test_download_table_from_storage_api_exports_to_temp_dir(self, tmp_path, monkeypatch):
        data_dir = _write_run_datadir(
            tmp_path,
            action="validate_config",
            create_input_files=False,
        )
        monkeypatch.setenv("KBC_DATADIR", str(data_dir))
        monkeypatch.setenv("KBC_URL", "https://connection.keboola.com")
        monkeypatch.setenv("KBC_TOKEN", "dummy-token")

        export_dirs: list[str] = []
        storage_client = MagicMock()

        def _fake_export(table_id, path_name):
            export_dirs.append(path_name)
            dest = os.path.join(path_name, "EMAIL_DETAILS_GROSS_NET_SALES.csv")
            Path(dest).write_text("EMAIL\nrecipient@example.com\n", encoding="utf-8")
            return dest

        storage_client.tables.export_to_file.side_effect = _fake_export
        files_in = data_dir / "in" / "files"

        with patch("component.StorageClient", return_value=storage_client):
            comp = Component()
            table_path = comp._download_table_from_storage_api("EMAIL_DETAILS_GROSS_NET_SALES.csv")

        assert Path(table_path).exists()
        assert len(export_dirs) == 1
        assert Path(export_dirs[0]).resolve() != files_in.resolve()
        assert not Path(export_dirs[0]).is_relative_to(data_dir / "in")
        assert os.listdir(files_in) == []
