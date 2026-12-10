'''
Created on 12. 11. 2018

@author: esner
'''
import csv
import json
import os
import tempfile
import unittest
import mock
from freezegun import freeze_time
from keboola.component.exceptions import UserException

from component import Component
from tiktok.client import (
    GMV_MAX_REPORT_ENDPOINT,
    GMV_MAX_STORE_LIST_ENDPOINT,
    INTEGRATED_REPORTS_ENDPOINT,
    TikTokClient,
    TikTokClientException,
)


def _write_config(data_dir, parameters):
    os.makedirs(os.path.join(data_dir, "out", "tables"), exist_ok=True)
    os.makedirs(os.path.join(data_dir, "in"), exist_ok=True)
    config = {
        "parameters": parameters,
        "action": "run",
    }
    with open(os.path.join(data_dir, "config.json"), "w") as f:
        json.dump(config, f)


class TestComponent(unittest.TestCase):

    # set global time to 2010-10-10 - affects functions like datetime.now()
    @freeze_time("2010-10-10")
    # set KBC_DATADIR env to non-existing dir
    @mock.patch.dict(os.environ, {'KBC_DATADIR': './non-existing-dir'})
    def test_run_no_cfg_fails(self):
        with self.assertRaises(ValueError):
            comp = Component()
            comp.run()

    def test_split_date_range_daily_30_day_chunks(self):
        chunks = Component._split_date_range("2026-01-01", "2026-01-31", 30)
        self.assertEqual(chunks, [("2026-01-01", "2026-01-30"), ("2026-01-31", "2026-01-31")])

    def test_split_date_range_daily_exact_multiple(self):
        chunks = Component._split_date_range("2026-01-01", "2026-03-01", 30)
        self.assertEqual(chunks, [("2026-01-01", "2026-01-30"), ("2026-01-31", "2026-03-01")])

    def test_split_date_range_hourly_1_day_chunks(self):
        chunks = Component._split_date_range("2026-02-01", "2026-02-03", 1)
        self.assertEqual(
            chunks,
            [("2026-02-01", "2026-02-01"), ("2026-02-02", "2026-02-02"), ("2026-02-03", "2026-02-03")],
        )

    def test_split_date_range_single_day(self):
        chunks = Component._split_date_range("2026-05-10", "2026-05-10", 30)
        self.assertEqual(chunks, [("2026-05-10", "2026-05-10")])

    def test_split_date_range_default_365_days(self):
        chunks = Component._split_date_range("2025-01-01", "2026-01-05", 365)
        self.assertEqual(chunks, [("2025-01-01", "2025-12-31"), ("2026-01-01", "2026-01-05")])

    def test_split_date_range_start_after_end_raises(self):
        with self.assertRaises(UserException):
            Component._split_date_range("2026-02-10", "2026-02-01", 30)

    def test_chunk_days_selection(self):
        self.assertEqual(Component._get_gmv_max_chunk_days(["campaign_id", "stat_time_hour"]), 1)
        self.assertEqual(Component._get_gmv_max_chunk_days(["campaign_id", "stat_time_day"]), 30)
        self.assertEqual(Component._get_gmv_max_chunk_days(["campaign_id"]), 365)

    def test_gmv_max_store_discovery_and_report_run(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1"],
                "report_settings": {
                    "report_type": "GMV_MAX",
                    "dimensions": "campaign_id, stat_time_day",
                    "metrics": "cost, orders",
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-05",
                },
                "destination": {
                    "output_table_name": "gmv_max_report",
                    "incremental": True,
                },
            })

            def fake_get(self_client, endpoint_path, params=None):
                if endpoint_path == GMV_MAX_STORE_LIST_ENDPOINT:
                    return {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "store_list": [
                                {"store_id": "store_1", "store_name": "Shop One", "is_gmv_max_available": True},
                                {"store_id": "store_disabled", "store_name": "Disabled", "is_gmv_max_available": False},
                                {"store_id": "store_2", "store_name": "Shop Two", "is_gmv_max_available": True},
                            ]
                        },
                    }
                if endpoint_path == GMV_MAX_REPORT_ENDPOINT:
                    store_id = json.loads(params["store_ids"])[0]
                    page = params.get("page", 1)
                    if store_id == "store_1" and page == 1:
                        return {
                            "code": 0,
                            "message": "OK",
                            "data": {
                                "page_info": {"page": 1, "total_page": 2},
                                "list": [
                                    {
                                        "dimensions": {"campaign_id": "cmp_1", "stat_time_day": "2026-01-01"},
                                        "metrics": {"cost": "10.50", "orders": "2"},
                                    }
                                ],
                            },
                        }
                    if store_id == "store_1" and page == 2:
                        return {
                            "code": 0,
                            "message": "OK",
                            "data": {
                                "page_info": {"page": 2, "total_page": 2},
                                "list": [
                                    {
                                        "dimensions": {"campaign_id": "cmp_2", "stat_time_day": "2026-01-02"},
                                        "metrics": {"cost": "20.00", "orders": "5"},
                                    }
                                ],
                            },
                        }
                    return {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "page_info": {"page": 1, "total_page": 1},
                            "list": [
                                {
                                    "dimensions": {"campaign_id": "cmp_3", "stat_time_day": "2026-01-01"},
                                    "metrics": {"cost": "7.25", "orders": "1"},
                                }
                            ],
                        },
                    }
                raise AssertionError(f"Unexpected endpoint: {endpoint_path}")

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(TikTokClient, "get", autospec=True, side_effect=fake_get) as mock_get:
                comp = Component()
                comp.run()

            # 1 store list call + 2 pages for store_1 + 1 page for store_2 (store_disabled skipped)
            self.assertEqual(mock_get.call_count, 4)
            report_calls = [
                call.kwargs["params"]
                for call in mock_get.call_args_list
                if call.kwargs["endpoint_path"] == GMV_MAX_REPORT_ENDPOINT
            ]
            self.assertEqual(len(report_calls), 3)
            # Each request sends exactly one store_id
            for params in report_calls:
                self.assertEqual(len(json.loads(params["store_ids"])), 1)
                self.assertNotIn("service_type", params)
                self.assertNotIn("data_level", params)

            # Verify manifest columns and primary key include ex_store_id
            manifest_path = os.path.join(tmpdir, "out", "tables", "gmv_max_report.csv.manifest")
            with open(manifest_path) as f:
                manifest = json.load(f)
            self.assertEqual(
                manifest["columns"],
                ["ex_advertiser_id", "ex_store_id", "campaign_id", "stat_time_day", "cost", "orders"],
            )
            self.assertEqual(
                manifest["primary_key"],
                ["ex_advertiser_id", "ex_store_id", "campaign_id", "stat_time_day"],
            )

            # Verify CSV slice contents
            slice_1 = os.path.join(tmpdir, "out", "tables", "gmv_max_report.csv", "adv_1_store_1.csv")
            slice_2 = os.path.join(tmpdir, "out", "tables", "gmv_max_report.csv", "adv_1_store_2.csv")
            self.assertTrue(os.path.exists(slice_1))
            self.assertTrue(os.path.exists(slice_2))
            self.assertFalse(
                os.path.exists(os.path.join(tmpdir, "out", "tables", "gmv_max_report.csv", "adv_1_store_disabled.csv"))
            )
            with open(slice_1) as f:
                rows_1 = list(csv.reader(f))
            self.assertEqual(
                rows_1,
                [
                    ["adv_1", "store_1", "cmp_1", "2026-01-01", "10.50", "2"],
                    ["adv_1", "store_1", "cmp_2", "2026-01-02", "20.00", "5"],
                ],
            )
            with open(slice_2) as f:
                rows_2 = list(csv.reader(f))
            self.assertEqual(rows_2, [["adv_1", "store_2", "cmp_3", "2026-01-01", "7.25", "1"]])

    def test_gmv_max_manual_store_ids_overrides_discovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1"],
                "report_settings": {
                    "report_type": "GMV_MAX",
                    "store_ids": ["manual_1", "manual_2"],
                    "dimensions": "campaign_id, stat_time_day",
                    "metrics": "cost",
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-02",
                },
                "destination": {
                    "output_table_name": "gmv_max_manual",
                    "incremental": False,
                },
            })

            def fake_get(self_client, endpoint_path, params=None):
                if endpoint_path == GMV_MAX_STORE_LIST_ENDPOINT:
                    raise AssertionError("Store discovery should not be called when store_ids are configured")
                return {
                    "code": 0,
                    "message": "OK",
                    "data": {"page_info": {"page": 1, "total_page": 1}, "list": []},
                }

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(TikTokClient, "get", autospec=True, side_effect=fake_get) as mock_get:
                comp = Component()
                comp.run()

            self.assertEqual(mock_get.call_count, 2)
            requested_stores = [
                json.loads(call.kwargs["params"]["store_ids"])
                for call in mock_get.call_args_list
            ]
            self.assertEqual(requested_stores, [["manual_1"], ["manual_2"]])

    def test_gmv_max_dimension_count_validation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1"],
                "report_settings": {
                    "report_type": "GMV_MAX",
                    "dimensions": "campaign_id, stat_time_day, item_group_id, room_id",
                    "metrics": "cost",
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-02",
                },
                "destination": {
                    "output_table_name": "gmv_max_too_many_dims",
                    "incremental": False,
                },
            })

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}):
                comp = Component()
                with self.assertRaises(UserException) as ctx:
                    comp.run()
                self.assertIn("at most 3 dimensions", str(ctx.exception))

    def test_gmv_max_api_error_passthrough_and_permission_hint(self):
        client = TikTokClient("test-token")

        with mock.patch.object(
            TikTokClient,
            "get",
            return_value={"code": 40002, "message": "No permission to access GMV Max API"},
        ):
            with self.assertRaises(TikTokClientException) as ctx:
                client.get_gmv_max_stores("adv_1")
            self.assertIn("40002", str(ctx.exception))
            self.assertIn("No permission to access GMV Max API", str(ctx.exception))
            self.assertIn("re-authorize", str(ctx.exception))

        with mock.patch.object(
            TikTokClient,
            "get",
            return_value={"code": 40000, "message": "Invalid dimension grouping"},
        ):
            with self.assertRaises(TikTokClientException) as ctx:
                list(client.get_gmv_max_report("adv_1", "store_1", ["campaign_id"], ["cost"], "2026-01-01", "2026-01-01"))
            self.assertIn("Invalid dimension grouping", str(ctx.exception))
            self.assertNotIn("re-authorize", str(ctx.exception))

    def test_gmv_max_api_error_wrapped_as_user_exception(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1"],
                "report_settings": {
                    "report_type": "GMV_MAX",
                    "store_ids": ["store_1"],
                    "dimensions": "campaign_id, stat_time_day",
                    "metrics": "cost",
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-02",
                },
                "destination": {
                    "output_table_name": "gmv_max_err",
                    "incremental": False,
                },
            })

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(
                     TikTokClient,
                     "get",
                     return_value={"code": 40105, "message": "Access token does not have GMV Max scope"},
                 ):
                comp = Component()
                with self.assertRaises(UserException) as ctx:
                    comp.run()
                self.assertIn("Access token does not have GMV Max scope", str(ctx.exception))
                self.assertIn("re-authorize", str(ctx.exception))

    def test_load_store_ids_sync_action(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1", "adv_2"],
            })

            def fake_get(self_client, endpoint_path, params=None):
                if params["advertiser_id"] == "adv_1":
                    return {
                        "code": 0,
                        "message": "OK",
                        "data": {
                            "store_list": [
                                {"store_id": "s1", "store_name": "Main Shop", "is_gmv_max_available": True},
                                {"store_id": "s2", "store_name": "Unavailable", "is_gmv_max_available": False},
                            ]
                        },
                    }
                return {
                    "code": 0,
                    "message": "OK",
                    "data": {
                        "store_list": [
                            {"store_id": "s1", "store_name": "Main Shop", "is_gmv_max_available": True},
                            {"store_id": "s3", "store_name": "Second Shop", "is_gmv_max_available": True},
                        ]
                    },
                }

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(TikTokClient, "get", autospec=True, side_effect=fake_get):
                comp = Component()
                elements = comp.fetch_store_ids()

            self.assertEqual(
                [(e.value, e.label) for e in elements],
                [("s1", "Main Shop [s1]"), ("s3", "Second Shop [s3]")],
            )

    def test_existing_basic_report_unchanged(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1"],
                "report_settings": {
                    "report_type": "BASIC",
                    "service_type": "AUCTION",
                    "data_level": "AUCTION_CAMPAIGN",
                    "dimensions": "campaign_id, stat_time_day",
                    "metrics": "spend",
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-05",
                },
                "destination": {
                    "output_table_name": "basic_report",
                    "incremental": True,
                },
            })

            def fake_get(self_client, endpoint_path, params=None):
                self.assertEqual(endpoint_path, INTEGRATED_REPORTS_ENDPOINT)
                return {
                    "code": 0,
                    "message": "OK",
                    "data": {
                        "page_info": {"page": 1, "total_page": 1},
                        "list": [
                            {
                                "dimensions": {"campaign_id": "c1", "stat_time_day": "2026-01-01"},
                                "metrics": {"spend": "42.0"},
                            }
                        ],
                    },
                }

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(TikTokClient, "get", autospec=True, side_effect=fake_get) as mock_get:
                comp = Component()
                comp.run()

            self.assertEqual(mock_get.call_count, 1)
            manifest_path = os.path.join(tmpdir, "out", "tables", "basic_report.csv.manifest")
            with open(manifest_path) as f:
                manifest = json.load(f)
            self.assertEqual(
                manifest["columns"],
                ["ex_advertiser_id", "campaign_id", "stat_time_day", "spend"],
            )
            self.assertEqual(
                manifest["primary_key"],
                ["ex_advertiser_id", "campaign_id", "stat_time_day"],
            )

    def test_gmv_max_store_id_path_traversal_sanitized(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1"],
                "report_settings": {
                    "report_type": "GMV_MAX",
                    "store_ids": ["../../outside"],
                    "dimensions": "campaign_id, stat_time_day",
                    "metrics": "cost",
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-01",
                },
                "destination": {
                    "output_table_name": "gmv_max_safe",
                    "incremental": False,
                },
            })

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(
                     TikTokClient,
                     "get",
                     return_value={"code": 0, "message": "OK", "data": {"page_info": {"total_page": 1}, "list": []}},
                 ):
                comp = Component()
                comp.run()

            slice_dir = os.path.join(tmpdir, "out", "tables", "gmv_max_safe.csv")
            self.assertEqual(os.listdir(slice_dir), ["adv_1_______outside.csv"])
            self.assertFalse(os.path.exists(os.path.join(tmpdir, "out", "outside.csv")))

    def test_gmv_max_over_365_days_without_time_dimension_raises(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1"],
                "report_settings": {
                    "report_type": "GMV_MAX",
                    "store_ids": ["store_1"],
                    "dimensions": "campaign_id",
                    "metrics": "cost",
                    "date_from": "2025-01-01",
                    "date_to": "2026-01-05",
                },
                "destination": {
                    "output_table_name": "gmv_max_long_no_time",
                    "incremental": True,
                },
            })

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(TikTokClient, "get") as mock_get:
                comp = Component()
                with self.assertRaises(UserException) as ctx:
                    comp.run()
                self.assertIn("without a time dimension", str(ctx.exception))
                mock_get.assert_not_called()

    def test_gmv_max_multiple_advertisers_scopes_manual_store_ids(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_config(tmpdir, {
                "#access_token": "test-token",
                "advertiser_id": ["adv_1", "adv_2"],
                "report_settings": {
                    "report_type": "GMV_MAX",
                    "store_ids": ["store_1", "store_2", "store_missing"],
                    "dimensions": "campaign_id, stat_time_day",
                    "metrics": "cost",
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-01",
                },
                "destination": {
                    "output_table_name": "gmv_max_multi_adv",
                    "incremental": False,
                },
            })

            def fake_get(self_client, endpoint_path, params=None):
                if endpoint_path == GMV_MAX_STORE_LIST_ENDPOINT:
                    if params["advertiser_id"] == "adv_1":
                        return {
                            "code": 0,
                            "message": "OK",
                            "data": {"store_list": [{"store_id": "store_1", "is_gmv_max_available": True}]},
                        }
                    return {
                        "code": 0,
                        "message": "OK",
                        "data": {"store_list": [{"store_id": "store_2", "is_gmv_max_available": True}]},
                    }
                return {
                    "code": 0,
                    "message": "OK",
                    "data": {"page_info": {"page": 1, "total_page": 1}, "list": []},
                }

            with mock.patch.dict(os.environ, {"KBC_DATADIR": tmpdir}), \
                 mock.patch.object(TikTokClient, "get", autospec=True, side_effect=fake_get) as mock_get, \
                 mock.patch("component.logging.warning") as mock_warning:
                comp = Component()
                comp.run()

            report_pairs = [
                (call.kwargs["params"]["advertiser_id"], json.loads(call.kwargs["params"]["store_ids"])[0])
                for call in mock_get.call_args_list
                if call.kwargs["endpoint_path"] == GMV_MAX_REPORT_ENDPOINT
            ]
            self.assertEqual(report_pairs, [("adv_1", "store_1"), ("adv_2", "store_2")])
            self.assertTrue(
                any("store_missing" in str(call.args[0]) for call in mock_warning.call_args_list)
            )


if __name__ == "__main__":
    # import sys;sys.argv = ['', 'Test.testName']
    unittest.main()
