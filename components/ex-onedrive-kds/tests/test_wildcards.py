"""End-to-end wildcard behaviour tests.

The OneDrive Graph layer is mocked: `_get_folder_contents_onedrive` returns a
fake folder tree, and the actual download is replaced with a recorder that
captures which file names the wildcard machinery decided to fetch. This locks
in the empirically-observed behaviour against a representative folder layout.
"""

from unittest import mock

import pytest

from client.client import OneDriveClient, OneDriveClientException


def _file(name, item_id):
    return {
        "name": name,
        "id": item_id,
        "file": {},
        "lastModifiedDateTime": "2025-01-01T00:00:00Z",
        "@microsoft.graph.downloadUrl": f"https://example.invalid/{item_id}",
    }


def _folder(name, item_id, child_count=0):
    return {"name": name, "id": item_id, "folder": {"childCount": child_count}}


ROOT_TREE = {
    "root": [
        _folder("data_tests", "id_data_tests", 1),
        _folder("Documents", "id_documents", 1),
        _folder("Moje testovací složka s nabodeníčky", "id_outer", 1),
        _folder("Pictures", "id_pictures", 0),
        _file("průvodce.pdf", "id_root_pdf"),
        _file("zápis.xlsx", "id_root_xlsx"),
    ],
    "id_data_tests": [
        _file("Book.xlsx", "id_book"),
    ],
    "id_documents": [
        _file("lokace.xlsx", "id_loc"),
    ],
    "id_outer": [
        _folder("vnořená složka s nabodeníčky", "id_inner", 3),
    ],
    "id_inner": [
        _file("tabulka.xlsx", "id_inner_xlsx1"),
        _file("dokument s nabodeníčky.pdf", "id_inner_pdf"),
        _file("zápis s nabodeníčky.xlsx", "id_inner_xlsx2"),
    ],
    "id_pictures": [],
    # An explicit-file-path layout: the requested file sits in `reports/rates/`,
    # and an `archive` subfolder below it holds an older copy of the same name.
    "id_reports": [
        _folder("rates", "id_rates", 2),
    ],
    "id_rates": [
        _file("forecast.xlsx", "id_forecast_current"),
        _folder("archive", "id_rates_archive", 1),
    ],
    "id_rates_archive": [
        _file("forecast.xlsx", "id_forecast_archived"),
    ],
}

ROOT_TREE["root"].append(_folder("reports", "id_reports", 1))


def _run_download(file_path, include_subfolders=True):
    """Drive `download_files` with a mocked Graph layer; return the list of
    downloaded file names in the order the wildcard code decided to fetch them.
    """
    client = OneDriveClient.__new__(OneDriveClient)
    client.base_url = "https://graph.microsoft.com/v1.0/me"
    client.client_type = "OneDrive"
    client.files_out_folder = "/tmp/ignored"
    client.downloaded_files = []
    client.freshest_file_timestamp = None
    client.include_subfolders = include_subfolders
    client._download_source = {}

    captured = []

    def fake_list(drive_type, folder_id):
        return ROOT_TREE[folder_id]

    def fake_resolve(drive_type, folder_path):
        if folder_path is None or folder_path == "/":
            return "root"
        folder_id = "root"
        for name in [c for c in folder_path.strip("/").split("/") if c]:
            children = ROOT_TREE[folder_id]
            match = next((c for c in children if c.get("folder") is not None and c["name"] == name), None)
            assert match is not None, f"Test fixture missing folder {name!r} under {folder_id!r}"
            folder_id = match["id"]
        return folder_id

    def fake_download(url, output_path, filename, source_folder=None):
        captured.append(filename)

    with (
        mock.patch.object(OneDriveClient, "_get_folder_contents_onedrive", side_effect=fake_list),
        mock.patch.object(OneDriveClient, "_resolve_folder_id", side_effect=fake_resolve),
        mock.patch.object(OneDriveClient, "_download_file_from_onedrive_url", side_effect=fake_download),
    ):
        client.download_files(file_path=file_path, output_dir="/tmp/ignored")
    return captured


def test_bare_filename_walks_entire_drive():
    # `Book.xlsx` has no '*', so folder_mask is None and recursion enters every
    # subfolder. The file is found only in data_tests/.
    downloaded = _run_download("Book.xlsx")
    assert downloaded == ["Book.xlsx"]


def test_accent_path_star_pdf_recurses_into_subfolder():
    # `Moje.../*.pdf` looks like "PDFs at this folder", but mask=*.pdf produces
    # folder_mask=* which recurses into subfolders, so the nested PDF gets picked up.
    downloaded = _run_download("Moje testovací složka s nabodeníčky/*.pdf")
    assert downloaded == ["dokument s nabodeníčky.pdf"]


def test_accent_path_star_anything_matches_subfolder_contents():
    # `Moje.../*/*` descends one level (folder_mask=*) and matches every child file.
    downloaded = _run_download("Moje testovací složka s nabodeníčky/*/*")
    assert sorted(downloaded) == sorted(
        [
            "tabulka.xlsx",
            "dokument s nabodeníčky.pdf",
            "zápis s nabodeníčky.xlsx",
        ]
    )


def test_accent_path_star_pdf_nested_picks_only_pdf():
    # `Moje.../*/*.pdf` descends one level, then filters by *.pdf — 1 file.
    downloaded = _run_download("Moje testovací složka s nabodeníčky/*/*.pdf")
    assert downloaded == ["dokument s nabodeníčky.pdf"]


def test_double_star_silently_acts_like_single_star():
    # `**/*.pdf` does NOT fail; it silently recurses into subfolders matching * and
    # filters *.pdf there. Files at the search-root never match because fnmatch
    # tests them against the full `**/*.pdf` (which expects a /).
    downloaded = _run_download("**/*.pdf")
    assert downloaded == ["dokument s nabodeníčky.pdf"]


def test_extension_wildcard_at_root_is_recursive():
    # `*.pdf` at root: folder_mask is None → recurses into every subfolder.
    # Matches both root-level and nested PDFs.
    downloaded = _run_download("*.pdf")
    assert sorted(downloaded) == ["dokument s nabodeníčky.pdf", "průvodce.pdf"]


def test_leading_slash_is_equivalent_to_no_slash():
    # `/Moje.../*/*` and `Moje.../*/*` produce identical results — leading slash is stripped by os.path.normpath.
    a = _run_download("/Moje testovací složka s nabodeníčky/*/*")
    b = _run_download("Moje testovací složka s nabodeníčky/*/*")
    assert sorted(a) == sorted(b)


# --- Explicit file path: subfolder recursion (CFTL-775) -----------------------
#
# An explicit path like `reports/rates/forecast.xlsx` is split into
# folder=`reports/rates/` + mask=`forecast.xlsx`. Because the mask has no `*`,
# `_create_folder_mask` returns None, which historically meant "descend into
# every subfolder" — so an identically-named file in `archive/` was fetched too
# and, since output is flat, overwrote the requested one.

EXPLICIT_PATH = "reports/rates/forecast.xlsx"


def test_explicit_path_recurses_into_subfolders_by_default():
    # Legacy behaviour, preserved: the archived copy is picked up as well, which
    # is exactly the overwrite the customer reported.
    downloaded = _run_download(EXPLICIT_PATH)
    assert downloaded == ["forecast.xlsx", "forecast.xlsx"]


def test_explicit_path_with_subfolders_disabled_returns_only_requested_file():
    # The fix: only the folder named in the path is searched.
    downloaded = _run_download(EXPLICIT_PATH, include_subfolders=False)
    assert downloaded == ["forecast.xlsx"]


def test_disabling_subfolders_does_not_affect_files_in_target_folder():
    # Every file in the specified folder is still matched, wildcards included.
    downloaded = _run_download("reports/rates/*", include_subfolders=False)
    assert downloaded == ["forecast.xlsx"]


def test_disabling_subfolders_stops_wildcard_recursion_too():
    # `*.pdf` at root normally walks the whole drive; with subfolders off it is
    # limited to root-level files.
    downloaded = _run_download("*.pdf", include_subfolders=False)
    assert downloaded == ["průvodce.pdf"]


def test_legacy_results_are_pinned_to_literal_expectations():
    # Pinned against the behaviour observed on the released version, so a future
    # change to the traversal cannot silently alter the default path. These are
    # literal expectations on purpose - comparing the default against
    # include_subfolders=True would only assert that a function equals itself.
    assert _run_download("Book.xlsx") == ["Book.xlsx"]
    assert _run_download("Moje testovací složka s nabodeníčky/*.pdf") == ["dokument s nabodeníčky.pdf"]
    assert _run_download("**/*.pdf") == ["dokument s nabodeníčky.pdf"]
    assert sorted(_run_download("*.pdf")) == ["dokument s nabodeníčky.pdf", "průvodce.pdf"]
    assert sorted(_run_download("Moje testovací složka s nabodeníčky/*/*")) == sorted(
        ["tabulka.xlsx", "dokument s nabodeníčky.pdf", "zápis s nabodeníčky.xlsx"]
    )


def test_path_needing_descent_fails_loudly_when_subfolders_disabled():
    # A wildcard before the filename can only match by descending. With
    # subfolders off it can never match, so the component must fail instead of
    # succeeding with an empty output.
    with pytest.raises(OneDriveClientException, match="Include subfolders"):
        _run_download("db_exports/2022_*/*.csv", include_subfolders=False)


def test_path_needing_descent_still_works_when_subfolders_enabled():
    # The same path is a documented, supported pattern in the default mode.
    assert _run_download("Moje testovací složka s nabodeníčky/*/*.pdf") == ["dokument s nabodeníčky.pdf"]


def test_constructor_stores_include_subfolders():
    # Guards the production wiring: the flag must survive __init__, not just be
    # hand-set by the test helper.
    with mock.patch.object(OneDriveClient, "_configure_client", return_value=None):
        client = OneDriveClient(
            refresh_token="t",
            files_out_folder="/tmp/ignored",
            client_id="id",
            client_secret="secret",
            include_subfolders=False,
        )
    assert client.include_subfolders is False
    assert client._download_source == {}


def test_constructor_defaults_to_including_subfolders():
    with mock.patch.object(OneDriveClient, "_configure_client", return_value=None):
        client = OneDriveClient(
            refresh_token="t",
            files_out_folder="/tmp/ignored",
            client_id="id",
            client_secret="secret",
        )
    assert client.include_subfolders is True


# --- Overwrite warning -------------------------------------------------------


def test_overwrite_warning_names_the_winning_and_the_losing_folder(caplog):
    # Deliberately non-overlapping folder names: with nested paths one string is
    # a substring of the other, so the assertions could not fail independently.
    client = OneDriveClient.__new__(OneDriveClient)
    client.downloaded_files = []
    client._download_source = {}
    client._handle_existing_file("forecast.xlsx", "alpha/")
    with caplog.at_level("WARNING"):
        client._handle_existing_file("forecast.xlsx", "beta/")
    assert "'beta/' overwrote the one from 'alpha/'" in caplog.text


def test_overwrite_warning_pairs_each_collision_with_its_predecessor(caplog):
    client = OneDriveClient.__new__(OneDriveClient)
    client.downloaded_files = []
    client._download_source = {}
    client._handle_existing_file("f.xlsx", "alpha/")
    with caplog.at_level("WARNING"):
        client._handle_existing_file("f.xlsx", "beta/")
        client._handle_existing_file("f.xlsx", "gamma/")
    assert "'beta/' overwrote the one from 'alpha/'" in caplog.text
    assert "'gamma/' overwrote the one from 'beta/'" in caplog.text


def test_real_download_path_reports_the_folder_each_file_came_from(caplog, tmp_path):
    """The provenance must survive the real `_download_file_from_onedrive_url`.

    The earlier tests stubbed that method out entirely, so a wrong or missing
    `source_folder` argument went unnoticed. Here only the HTTP layer is mocked.
    """
    client = OneDriveClient.__new__(OneDriveClient)
    client.base_url = "https://graph.microsoft.com/v1.0/me"
    client.client_type = "OneDrive"
    client.files_out_folder = str(tmp_path)
    client.downloaded_files = []
    client.freshest_file_timestamp = None
    client.include_subfolders = True
    client._download_source = {}

    class _Response:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        @staticmethod
        def iter_content(chunk_size=8192):
            yield b"payload"

    def fake_list(drive_type, folder_id):
        return ROOT_TREE[folder_id]

    def fake_resolve(drive_type, folder_path):
        if folder_path is None or folder_path == "/":
            return "root"
        folder_id = "root"
        for name in [c for c in folder_path.strip("/").split("/") if c]:
            children = ROOT_TREE[folder_id]
            match = next((c for c in children if c.get("folder") is not None and c["name"] == name), None)
            assert match is not None, f"Test fixture missing folder {name!r} under {folder_id!r}"
            folder_id = match["id"]
        return folder_id

    with (
        mock.patch.object(OneDriveClient, "_get_folder_contents_onedrive", side_effect=fake_list),
        mock.patch.object(OneDriveClient, "_resolve_folder_id", side_effect=fake_resolve),
        mock.patch.object(OneDriveClient, "get_raw", return_value=_Response()),
        caplog.at_level("WARNING"),
    ):
        client.download_files(file_path=EXPLICIT_PATH, output_dir=str(tmp_path))

    # Both copies were fetched (legacy mode) and the warning names real folders.
    assert client.downloaded_files == ["forecast.xlsx", "forecast.xlsx"]
    assert "archive" in caplog.text
    assert "rates" in caplog.text
    assert "overwrote" in caplog.text
    # The recorded provenance is a folder path, not the filename mask.
    assert "forecast.xlsx" not in client._download_source["forecast.xlsx"]


def test_overwrite_warning_falls_back_cleanly_without_provenance(caplog):
    # Defensive: a missing source folder must not render the literal string
    # "None" into the warning.
    client = OneDriveClient.__new__(OneDriveClient)
    client.downloaded_files = []
    client._download_source = {}
    client._handle_existing_file("f.xlsx", None)
    with caplog.at_level("WARNING"):
        client._handle_existing_file("f.xlsx", "beta/")
    assert "has been overwritten" in caplog.text
    assert "None" not in caplog.text
