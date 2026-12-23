"""
The component must run on stacks without internet access, so every DuckDB extension it needs comes from the image
(see the Dockerfile). The tests turn autoinstall off, so they fail on a missing extension even when the machine
running them is online. An explicit INSTALL ignores that setting: commands.verify also runs all tests without network.
"""
import json
import os
import tempfile
import unittest
from unittest import mock

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

import component
from keboola.component.exceptions import UserException
from component import Component
from configuration import Configuration


def make_component(**params):
    comp = Component.__new__(Component)
    comp.params = Configuration(source={}, data_selection={}, destination={}, **params)
    return comp


PROVIDERS = {
    "abs": {"abs_account_name": "account", "#abs_sas_token": "sas"},
    "s3": {"aws_region": "eu-west-1", "aws_key_id": "key", "#aws_key_secret": "secret"},
    "gcs": {"gcp_hmac_id": "key", "#gcp_hmac_secret": "secret"},
}


_connect = duckdb.connect


def connect_without_download(config):
    return _connect(config={**config, "autoinstall_known_extensions": False})


@mock.patch("component.duckdb.connect", side_effect=connect_without_download)
class TestDuckDBExtensionsFromImage(unittest.TestCase):
    def test_storage_secret_of_every_provider_loads_without_download(self, _connect):
        for provider, credentials in PROVIDERS.items():
            with self.subTest(provider=provider):
                comp = make_component(access_method="direct_storage", provider=provider, **credentials)

                conn = comp.init_connection()

                self.assertEqual(conn.execute("SELECT count(*) FROM duckdb_secrets()").fetchone(), (1,))

    def test_delta_scan_loads_without_download(self, _connect):
        comp = make_component(access_method="direct_storage", provider="abs", **PROVIDERS["abs"])
        conn = comp.init_connection()

        with tempfile.TemporaryDirectory() as table_dir:
            _write_delta_table(table_dir, pa.table({"id": pa.array([1, 2], pa.int64())}))

            rows = conn.execute(f"SELECT id FROM delta_scan('{table_dir}') ORDER BY id").fetchall()

        self.assertEqual(rows, [(1,), (2,)])

    def test_delta_scan_reads_table_through_its_v2_checkpoint(self, _connect):
        comp = make_component(access_method="direct_storage", provider="abs", **PROVIDERS["abs"])
        conn = comp.init_connection()

        with tempfile.TemporaryDirectory() as table_dir:
            _write_delta_table_with_v2_checkpoint(table_dir, pa.table({"id": pa.array([1, 2], pa.int64())}))

            query = f"SELECT id FROM delta_scan('{table_dir}') ORDER BY id"
            if component._running_duckdb_line() == "1.2":
                # DuckDB 1.2 cannot read it: the error tells the user which option to change.
                with self.assertRaisesRegex(UserException, "'DuckDB Version' to 1.3"):
                    with Component._direct_read_errors():
                        conn.execute(query)
                return
            rows = conn.execute(query).fetchall()

        self.assertEqual(rows, [(1,), (2,)])

    def test_table_with_catalog_commits_says_to_read_it_through_databricks(self, _connect):
        comp = make_component(access_method="direct_storage", provider="abs", **PROVIDERS["abs"])
        conn = comp.init_connection()
        protocol = {"minReaderVersion": 3, "minWriterVersion": 7,
                    "readerFeatures": ["catalogManaged"], "writerFeatures": ["catalogManaged"]}

        with tempfile.TemporaryDirectory() as table_dir:
            actions = _table_actions(table_dir, pa.table({"id": pa.array([1], pa.int64())}), protocol, {})
            os.makedirs(os.path.join(table_dir, "_delta_log"))
            with open(os.path.join(table_dir, "_delta_log", "00000000000000000000.json"), "w") as log:
                log.write("\n".join(json.dumps(action) for action in actions))

            with self.assertRaisesRegex(UserException, "Databricks SQL Query"):
                with Component._direct_read_errors():
                    conn.execute(f"SELECT id FROM delta_scan('{table_dir}')")


def _table_actions(table_dir: str, rows: pa.Table, protocol: dict, configuration: dict) -> list[dict]:
    pq.write_table(rows, os.path.join(table_dir, "part-0.parquet"))
    schema = {"type": "struct", "fields": [{"name": "id", "type": "long", "nullable": True, "metadata": {}}]}
    return [
        {"protocol": protocol},
        {"metaData": {"id": "00000000-0000-0000-0000-000000000000", "format": {"provider": "parquet", "options": {}},
                      "schemaString": json.dumps(schema), "partitionColumns": [], "configuration": configuration,
                      "createdTime": 1700000000000}},
        {"add": {"path": "part-0.parquet", "partitionValues": {}, "modificationTime": 1700000000000,
                 "dataChange": True, "size": os.path.getsize(os.path.join(table_dir, "part-0.parquet"))}},
    ]


def _write_delta_table(table_dir: str, rows: pa.Table):
    actions = _table_actions(table_dir, rows, {"minReaderVersion": 1, "minWriterVersion": 2}, {})
    os.makedirs(os.path.join(table_dir, "_delta_log"))
    with open(os.path.join(table_dir, "_delta_log", "00000000000000000000.json"), "w") as log:
        log.write("\n".join(json.dumps(action) for action in actions))


def _write_delta_table_with_v2_checkpoint(table_dir: str, rows: pa.Table):
    """The table state is only in the checkpoint: the commit that created the table is not in the log."""
    protocol = {"minReaderVersion": 3, "minWriterVersion": 7,
                "readerFeatures": ["v2Checkpoint"], "writerFeatures": ["v2Checkpoint"]}
    actions = _table_actions(table_dir, rows, protocol, {"delta.checkpointPolicy": "v2"})
    actions.append({"checkpointMetadata": {"version": 1}})
    log_dir = os.path.join(table_dir, "_delta_log")
    os.makedirs(log_dir)
    checkpoint = "00000000000000000001.checkpoint.11111111-2222-3333-4444-555555555555.json"
    with open(os.path.join(log_dir, checkpoint), "w") as log:
        log.write("\n".join(json.dumps(action) for action in actions) + "\n")
    with open(os.path.join(log_dir, "00000000000000000001.json"), "w") as log:
        log.write(json.dumps({"commitInfo": {"timestamp": 1700000000000, "operation": "OPTIMIZE"}}) + "\n")
    with open(os.path.join(log_dir, "_last_checkpoint"), "w") as log:
        log.write(json.dumps({
            "version": 1, "size": len(actions),
            "v2Checkpoint": {"path": checkpoint, "sizeInBytes": os.path.getsize(os.path.join(log_dir, checkpoint)),
                             "modificationTime": 1700000000000},
        }))


if __name__ == "__main__":
    unittest.main()
