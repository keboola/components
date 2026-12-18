import datetime
import json
import unittest
from pathlib import Path
from unittest import mock

import requests
from keboola.component import UserException
from keboola.json_to_csv import Parser, TableMapping

from client import MAX_CONFLICT_RETRIES, ToastClient
from component import Component, table_mappings_flattened_by_key


def _make_response(status_code: int = 200, json_data=None, headers: dict | None = None) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response.url = "https://toast.example.com/test"
    if headers:
        response.headers.update(headers)
    if json_data is not None:
        response._content = json.dumps(json_data).encode("utf-8")
        response.headers.setdefault("Content-Type", "application/json")
    else:
        response._content = b""
    return response


class TestToastClientPagination(unittest.TestCase):

    def _build_client(self) -> ToastClient:
        with mock.patch.object(ToastClient, "get_token", return_value="test-token"):
            return ToastClient("client-id", "client-secret", "https://toast.example.com")

    def test_single_page_without_next_page_token(self):
        client = self._build_client()
        responses = [
            _make_response(200, [{"guid": "item-1"}, {"guid": "item-2"}]),
        ]

        with mock.patch.object(client, "request", side_effect=responses) as mock_request:
            with self.assertLogs(level="INFO") as logs:
                result = client.menu_items("rest-123")

        self.assertEqual(result, [{"guid": "item-1"}, {"guid": "item-2"}])
        self.assertEqual(mock_request.call_count, 1)
        mock_request.assert_called_once_with("GET", "config/v2/menuItems", params=None)

        joined_logs = "\n".join(logs.output)
        self.assertIn("page 1", joined_logs)
        self.assertIn("2 items", joined_logs)
        self.assertIn("rest-123", joined_logs)
        self.assertIn("2 menu items total", joined_logs)

    def test_multiple_pages_via_toast_next_page_token_header(self):
        client = self._build_client()
        responses = [
            _make_response(
                200,
                [{"guid": "m-1"}, {"guid": "m-2"}],
                headers={"Toast-Next-Page-Token": "token-page-2"},
            ),
            _make_response(
                200,
                [{"guid": "m-3"}],
                headers={"toast-next-page-token": "token-page-3"},
            ),
            _make_response(
                200,
                [{"guid": "m-4"}, {"guid": "m-5"}],
            ),
        ]

        with mock.patch.object(client, "request", side_effect=responses) as mock_request:
            with self.assertLogs(level="INFO") as logs:
                result = client.menu_items("rest-456")

        self.assertEqual([r["guid"] for r in result], ["m-1", "m-2", "m-3", "m-4", "m-5"])
        self.assertEqual(mock_request.call_count, 3)
        self.assertEqual(
            mock_request.call_args_list,
            [
                mock.call("GET", "config/v2/menuItems", params=None),
                mock.call("GET", "config/v2/menuItems", params={"pageToken": "token-page-2"}),
                mock.call("GET", "config/v2/menuItems", params={"pageToken": "token-page-3"}),
            ],
        )
        for call in mock_request.call_args_list:
            params = call.kwargs.get("params") or {}
            self.assertNotIn("page", params)
            self.assertNotIn("pageSize", params)

        joined_logs = "\n".join(logs.output)
        self.assertIn("page 1", joined_logs)
        self.assertIn("page 2", joined_logs)
        self.assertIn("page 3", joined_logs)
        self.assertIn("5 menu items total", joined_logs)
        self.assertIn("rest-456", joined_logs)

    def test_409_during_paging_restarts_from_first_page_without_token(self):
        client = self._build_client()
        responses = [
            _make_response(
                200,
                [{"guid": "stale-1"}],
                headers={"Toast-Next-Page-Token": "stale-token"},
            ),
            _make_response(409, {"message": "Configuration changed during pagination"}),
            _make_response(
                200,
                [{"guid": "fresh-1"}],
                headers={"Toast-Next-Page-Token": "fresh-token"},
            ),
            _make_response(
                200,
                [{"guid": "fresh-2"}],
            ),
        ]

        with mock.patch.object(client, "request", side_effect=responses) as mock_request:
            result = client.dining_options("rest-789")

        self.assertEqual(result, [{"guid": "fresh-1"}, {"guid": "fresh-2"}])
        self.assertEqual(
            mock_request.call_args_list,
            [
                mock.call("GET", "config/v2/diningOptions", params=None),
                mock.call("GET", "config/v2/diningOptions", params={"pageToken": "stale-token"}),
                mock.call("GET", "config/v2/diningOptions", params=None),
                mock.call("GET", "config/v2/diningOptions", params={"pageToken": "fresh-token"}),
            ],
        )

    def test_409_exceeding_max_retries_raises_user_exception(self):
        client = self._build_client()
        responses = []
        for i in range(MAX_CONFLICT_RETRIES + 1):
            responses.append(
                _make_response(
                    200,
                    [{"guid": f"stale-{i}"}],
                    headers={"Toast-Next-Page-Token": f"tok-{i}"},
                )
            )
            responses.append(_make_response(409, {"message": "Conflict"}))

        with mock.patch.object(client, "request", side_effect=responses) as mock_request:
            with self.assertRaises(UserException) as ctx:
                client.menu_items("rest-999")

        self.assertIn("Error while getting menu items", str(ctx.exception))
        self.assertEqual(mock_request.call_count, (MAX_CONFLICT_RETRIES + 1) * 2)

    def test_all_config_and_labor_list_endpoints_paginate(self):
        client = self._build_client()
        cases = [
            ("dining_options", "config/v2/diningOptions"),
            ("break_types", "config/v2/breakTypes"),
            ("sales_categories", "config/v2/salesCategories"),
            ("void_reasons", "config/v2/voidReasons"),
            ("menu_items", "config/v2/menuItems"),
            ("employees", "labor/v1/employees"),
            ("jobs", "labor/v1/jobs"),
        ]

        for method_name, expected_path in cases:
            with self.subTest(endpoint=method_name):
                responses = [
                    _make_response(200, [{"guid": "1"}], headers={"Toast-Next-Page-Token": "next-1"}),
                    _make_response(200, [{"guid": "2"}]),
                ]
                with mock.patch.object(client, "request", side_effect=responses) as mock_request:
                    result = getattr(client, method_name)("rest-1")

                self.assertEqual(result, [{"guid": "1"}, {"guid": "2"}])
                self.assertEqual(
                    mock_request.call_args_list,
                    [
                        mock.call("GET", expected_path, params=None),
                        mock.call("GET", expected_path, params={"pageToken": "next-1"}),
                    ],
                )

    def test_time_entries_preserves_date_params_across_pages(self):
        client = self._build_client()
        start = datetime.datetime(2026, 1, 1, 0, 0, 0)
        end = datetime.datetime(2026, 1, 2, 0, 0, 0)
        expected_base = {
            "startDate": start.isoformat(timespec="milliseconds") + "+0000",
            "endDate": end.isoformat(timespec="milliseconds") + "+0000",
        }
        responses = [
            _make_response(200, [{"guid": "te-1"}], headers={"Toast-Next-Page-Token": "te-next"}),
            _make_response(200, [{"guid": "te-2"}]),
        ]

        with mock.patch.object(client, "request", side_effect=responses) as mock_request:
            result = client.time_entries("rest-1", start, end)

        self.assertEqual(result, [{"guid": "te-1"}, {"guid": "te-2"}])
        self.assertEqual(
            mock_request.call_args_list,
            [
                mock.call("GET", "labor/v1/timeEntries", params=expected_base),
                mock.call("GET", "labor/v1/timeEntries", params={**expected_base, "pageToken": "te-next"}),
            ],
        )

    def test_time_entries_formats_timezone_aware_dates_without_duplicate_offset(self):
        client = self._build_client()
        start = datetime.datetime.fromtimestamp(0, datetime.UTC)
        end = datetime.datetime(2026, 1, 2, 0, 0, 0)
        responses = [_make_response(200, [])]

        with mock.patch.object(client, "request", side_effect=responses) as mock_request:
            client.time_entries("rest-1", start, end)

        mock_request.assert_called_once_with(
            "GET",
            "labor/v1/timeEntries",
            params={
                "startDate": "1970-01-01T00:00:00.000+0000",
                "endDate": "2026-01-02T00:00:00.000+0000",
            },
        )


class TestParserMappings(unittest.TestCase):

    def test_menu_items_and_child_tables_mapping(self):
        mapping_path = Path(__file__).resolve().parent.parent / "src" / "parser_mapping.json"
        with open(mapping_path) as f:
            parser_mapping = json.load(f)

        expected_endpoints = {
            "menu_items",
            "sales_categories",
            "void_reasons",
            "break_types",
            "employees",
            "jobs",
            "time_entries",
            "payments",
        }
        self.assertTrue(expected_endpoints.issubset(parser_mapping.keys()))

        mapping = TableMapping.build_from_mapping_dict(parser_mapping["menu_items"])
        flat = table_mappings_flattened_by_key(mapping)
        self.assertEqual(
            set(flat.keys()),
            {"menu_items", "menu_items_optionGroups", "menu_items_images"},
        )

        sample = [
            {
                "guid": "mi-1",
                "entityType": "MenuItem",
                "name": "Burger",
                "optionGroups": [{"guid": "og-1", "entityType": "MenuOptionGroup", "externalId": "ext-1"}],
                "images": [{"url": "https://example.com/burger.png"}],
            }
        ]
        parser = Parser("menu_items", mapping, False)
        out = parser.parse_data(sample)
        self.assertEqual(len(out["menu_items"]), 1)
        self.assertEqual(len(out["menu_items_optionGroups"]), 1)
        self.assertEqual(len(out["menu_items_images"]), 1)

        employees_mapping = TableMapping.build_from_mapping_dict(parser_mapping["employees"])
        employees_flat = table_mappings_flattened_by_key(employees_mapping)
        self.assertEqual(
            employees_flat["employees_jobReferences"].primary_keys,
            ["guid", "employees_guid"],
        )


class TestPaymentDateLoop(unittest.TestCase):

    def test_download_payments_handles_aware_start_and_earlier_end_clock_time(self):
        comp = object.__new__(Component)
        comp.client = mock.MagicMock()
        comp.client.list_payment_ids.return_value = []

        start = datetime.datetime(2026, 1, 1, 18, 0, 0, tzinfo=datetime.UTC)
        end = datetime.datetime(2026, 1, 3, 9, 0, 0)
        comp.get_dates = mock.MagicMock(return_value=(end, start))

        comp.download_payments("rest-1")

        self.assertEqual(
            comp.client.list_payment_ids.call_args_list,
            [
                mock.call("rest-1", "20260101"),
                mock.call("rest-1", "20260102"),
                mock.call("rest-1", "20260103"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
