"""Offline tests of how the extractor writes Storage tables. All data is synthetic."""

import csv
import json
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pyairtable
import pyairtable.metadata

SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")
# `unittest discover -s tests` does not import tests/__init__.py, so add src/ here
sys.path.insert(0, SRC_DIR)

from component import VCR_SANITIZERS, Component, OrderedElasticDictWriter  # noqa: E402

FIELDS = [
    {"id": "f1", "name": "Name", "type": "singleLineText"},
    {"id": "f2", "name": "Amount", "type": "number", "options": {"precision": 2}},
    {"id": "f3", "name": "Pct", "type": "percent", "options": {"precision": 0}},
    {"id": "f4", "name": "Done", "type": "checkbox"},
    {"id": "f5", "name": "Attachments", "type": "multipleAttachments"},
    {"id": "f6", "name": "Late", "type": "singleLineText"},
    {"id": "f7", "name": "Due", "type": "date"},
    {"id": "f8", "name": "Seen at", "type": "dateTime"},
    {"id": "f9", "name": "Num", "type": "autoNumber"},
    {"id": "f10", "name": "Stars", "type": "rating"},
    {"id": "f11", "name": "Total", "type": "formula"},
    {"id": "f12", "name": "Money", "type": "currency", "options": {"precision": 0}},
    {"id": "f13", "name": "Cnt", "type": "count"},
    {"id": "f14", "name": "Made", "type": "createdTime"},
    {"id": "f15", "name": "Changed", "type": "lastModifiedTime"},
    {"id": "f16", "name": "Len", "type": "duration"},
    {"id": "f17", "name": "Roll", "type": "rollup"},
    {"id": "f18", "name": "Look", "type": "multipleLookupValues"},
]
BASE_SCHEMA = {
    "tables": [{"id": "tblX", "name": "Tasks", "fields": FIELDS, "views": []}]
}


def rec(i, **fields):
    return {
        "id": f"rec{i:03d}",
        "createdTime": "2026-01-01T10:00:00.000Z",
        "fields": fields,
    }


class WritingTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        (self.data_dir / "in").mkdir()
        self.out_tables = self.data_dir / "out" / "tables"
        self.out_tables.mkdir(parents=True)

    def run_component(
        self, batches, state=None, env=None, destination=None, schema=BASE_SCHEMA
    ):
        params = {"#api_key": "dummy", "base_id": "appX", "table_name": "tblX"}
        if destination is not None:
            params["destination"] = destination
        (self.data_dir / "config.json").write_text(
            json.dumps({"parameters": params, "action": "run"})
        )
        if state is not None:
            (self.data_dir / "in" / "state.json").write_text(json.dumps(state))
        environ = {"KBC_DATADIR": str(self.data_dir)}
        environ.update(env or {})

        def iterate(_self, **_kwargs):
            yield from batches

        def get_base_schema(*_a, **_k):
            if isinstance(schema, Exception):
                raise schema
            return schema

        with (
            mock.patch.dict(os.environ, environ),
            mock.patch.object(pyairtable.Table, "iterate", iterate),
            mock.patch.object(pyairtable.metadata, "get_base_schema", get_base_schema),
        ):
            Component().run()

    def read_csv(self, name):
        with open(self.out_tables / f"{name}.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        return rows[0], rows[1:]

    def read_manifest(self, name):
        return json.loads((self.out_tables / f"{name}.csv.manifest").read_text())

    @staticmethod
    def manifest_columns(manifest):
        """Columns listed in a manifest: schema names (new format) or column_metadata keys (legacy; may be empty)."""
        if manifest.get("schema"):
            return [c["name"] for c in manifest["schema"]]
        return list(manifest.get("column_metadata", {}).keys())

    @staticmethod
    def manifest_primary_key(manifest):
        if manifest.get("schema"):
            return [c["name"] for c in manifest["schema"] if c.get("primary_key")]
        return manifest.get("primary_key", [])

    def read_state(self):
        return json.loads((self.data_dir / "out" / "state.json").read_text())

    def tables(self):
        return sorted(p.name[: -len(".csv")] for p in self.out_tables.glob("*.csv"))


class TestChildTables(WritingTestCase):
    def test_child_tables_written(self):
        batch = [
            rec(
                1,
                Name="a",
                Attachments=[
                    {
                        "id": "att1",
                        "url": "https://example.invalid/1.png",
                        "thumbnails": {"small": {"url": "s1"}},
                    },
                    {"id": "att2", "url": "https://example.invalid/2.png"},
                ],
                Collaborators=[{"id": "usr1", "name": "Person One"}],
            ),
            rec(
                2,
                Name="b",
                Attachments=[{"id": "att3", "url": "https://example.invalid/3.png"}],
            ),
        ]
        self.run_component([batch], destination={"table_name": "Tasks"})
        self.assertEqual(
            self.tables(), ["Tasks", "Tasks__Attachments", "Tasks__Collaborators"]
        )

        header, rows = self.read_csv("Tasks__Attachments")
        self.assertEqual(len(rows), 3)
        self.assertEqual(header[:2], ["id", "parent_id"])
        self.assertIn("thumbnails_small_url", header)
        parents = {r[header.index("id")]: r[header.index("parent_id")] for r in rows}
        self.assertEqual(
            parents, {"att1": "rec001", "att2": "rec001", "att3": "rec002"}
        )
        _, collab = self.read_csv("Tasks__Collaborators")
        self.assertEqual(len(collab), 1)
        for name in ("Tasks__Attachments", "Tasks__Collaborators"):
            self.assertEqual(
                self.manifest_primary_key(self.read_manifest(name)), ["id", "parent_id"]
            )
        self.assertEqual(
            self.manifest_primary_key(self.read_manifest("Tasks")), ["record_id"]
        )
        self.assertEqual(set(self.read_state()["tables_columns"]), set(self.tables()))


class TestSchemaMatchesHeader(WritingTestCase):
    batches = [
        [rec(1, Name="a"), rec(2, Name="b")],
        [rec(3, Name="c", Late="x")],
    ]

    def test_late_field_new_manifest(self):
        self.run_component(self.batches, env={"KBC_DATA_TYPE_SUPPORT": "authoritative"})
        header, rows = self.read_csv("Tasks")
        self.assertIn("Late", header)
        self.assertEqual(len(rows), 3)
        manifest = self.read_manifest("Tasks")
        self.assertEqual(self.manifest_columns(manifest), header)
        self.assertEqual(self.manifest_primary_key(manifest), ["record_id"])

    def test_late_field_legacy_manifest(self):
        env = {
            "KBC_STACKID": "x",
            "KBC_DATA_TYPE_SUPPORT": "none",
            "KBC_PROJECT_FEATURE_GATES": "queuev2",
        }
        self.run_component(self.batches, env=env)
        header, _ = self.read_csv("Tasks")
        manifest = self.read_manifest("Tasks")
        self.assertNotIn("columns", manifest)
        # the library writes no column list in the legacy format; the CSV header is the single source
        self.assertEqual(self.manifest_columns(manifest) or header, header)
        self.assertEqual(self.manifest_primary_key(manifest), ["record_id"])

    def test_child_manifest_matches_header_both_modes(self):
        batches = [
            [rec(1, Attachments=[{"id": "a1"}])],
            [rec(2, Attachments=[{"id": "a2", "extra": "e"}])],
        ]
        for env in (
            {"KBC_DATA_TYPE_SUPPORT": "authoritative"},
            {"KBC_STACKID": "x", "KBC_DATA_TYPE_SUPPORT": "none"},
        ):
            self.run_component(batches, env=env, destination={"table_name": "Tasks"})
            header, _ = self.read_csv("Tasks__Attachments")
            manifest = self.read_manifest("Tasks__Attachments")
            self.assertEqual(self.manifest_columns(manifest) or header, header)
            self.assertEqual(self.manifest_primary_key(manifest), ["id", "parent_id"])
            self.assertIn("extra", header)


class TestTypes(WritingTestCase):
    def types(self):
        manifest = self.read_manifest("Tasks")
        return {c["name"]: c["data_type"]["base"]["type"] for c in manifest["schema"]}

    def test_type_mapping(self):
        record = rec(
            1,
            Name="a",
            Pct=0.5,
            Amount=1.5,
            Done=True,
            Due="2026-01-02",
            Attachments=[{"id": "a1", "url": "https://example.invalid/1"}],
        )
        record["fields"].update(
            {"Seen at": "2026-01-02T00:00:00.000Z", "Num": 1, "Stars": 3, "Total": "x"}
        )
        record["fields"].update(
            {"Money": 5, "Cnt": 2, "Made": "t", "Changed": "t", "Len": 60, "Roll": 1}
        )
        record["fields"].update({"Look": ["a"]})
        self.run_component([[record]], env={"KBC_DATA_TYPE_SUPPORT": "authoritative"})
        t = self.types()
        expected = {
            "record_id": "STRING",
            "record_created_time": "TIMESTAMP",
            "Name": "STRING",
            "Amount": "FLOAT",
            "Pct": "FLOAT",
            "Money": "FLOAT",
            "Done": "BOOLEAN",
            "Due": "DATE",
            "Seen_at": "TIMESTAMP",
            "Num": "INTEGER",
            "Stars": "INTEGER",
            "Cnt": "INTEGER",
            "Made": "TIMESTAMP",
            "Changed": "TIMESTAMP",
            "Total": "STRING",
            "Len": "STRING",
            "Roll": "STRING",
            "Look": "STRING",
        }
        for column, dtype in expected.items():
            self.assertEqual(t.get(column), dtype, column)
        # flattened sub-columns are not typed
        self.assertNotIn("Attachments", t)
        manifest = self.read_manifest("Tasks")
        pk = next(c for c in manifest["schema"] if c["name"] == "record_id")
        self.assertFalse(pk.get("nullable", False))
        _, rows = self.read_csv("Tasks")
        header, _ = self.read_csv("Tasks")
        self.assertEqual(rows[0][header.index("Pct")], "0.5")

    def test_flattened_column_not_typed_from_field_with_same_name(self):
        # only `Owner` is selected; its flattened `Owner_id` must not take the type of the numeric field `Owner id`
        fields = [
            {"id": "f1", "name": "Owner", "type": "singleCollaborator"},
            {"id": "f2", "name": "Owner id", "type": "number"},
            {"id": "f3", "name": "Amount", "type": "number"},
        ]
        schema = {"tables": [{"id": "tblX", "name": "Tasks", "fields": fields}]}
        owner = {"id": "usr123", "email": "a@example.invalid", "name": "Person One"}
        self.run_component(
            [[rec(1, Owner=owner, Amount=1.5)]],
            env={"KBC_DATA_TYPE_SUPPORT": "authoritative"},
            schema=schema,
        )
        t = self.types()
        self.assertEqual(t["Owner_id"], "STRING")
        self.assertEqual(t["Owner_email"], "STRING")
        self.assertEqual(t["Amount"], "FLOAT")
        header, rows = self.read_csv("Tasks")
        self.assertEqual(rows[0][header.index("Owner_id")], "usr123")

    def test_metadata_failure_all_string(self):
        with mock.patch.object(logging, "warning") as warning:
            self.run_component(
                [[rec(1, Name="a", Pct=0.5, Done=True)]],
                env={"KBC_DATA_TYPE_SUPPORT": "authoritative"},
                destination={"table_name": "Tasks"},
                schema=RuntimeError("403 forbidden"),
            )
        self.assertTrue(
            any(
                "Failed to fetch Airtable metadata" in c.args[0]
                for c in warning.call_args_list
            )
        )
        t = self.types()
        self.assertEqual(t["Pct"], "STRING")
        self.assertEqual(t["Done"], "STRING")
        self.assertEqual(t["record_created_time"], "TIMESTAMP")
        self.assertEqual(self.tables(), ["Tasks"])


class TestDebugRunRedaction(unittest.TestCase):
    """A platform debug run passes live responses through VCR_SANITIZERS before the component reads them."""

    def test_only_attachment_urls_redacted(self):
        link = "https://example.invalid/x"
        fields = {
            "url": link,
            "Button": {"label": "Open", "url": link},
            "Files": [
                {
                    "id": "att1",
                    "filename": "a.png",
                    "url": link,
                    "thumbnails": {"small": {"url": link, "width": 1, "height": 1}},
                }
            ],
        }
        body = json.dumps({"records": [rec(1, **fields)]})
        response = {"headers": {}, "body": {"string": body}}
        for sanitizer in VCR_SANITIZERS:
            response = sanitizer.before_record_response(response)
        result = json.loads(response["body"]["string"])["records"][0]["fields"]
        self.assertEqual(link, result["url"])
        self.assertEqual(link, result["Button"]["url"])
        self.assertEqual("REDACTED", result["Files"][0]["url"])
        self.assertEqual("REDACTED", result["Files"][0]["thumbnails"]["small"]["url"])


class TestState(WritingTestCase):
    def test_incremental_keeps_state_columns(self):
        state = {
            "last_run": "2026-01-01 00:00:00",
            "tables_columns": {
                "Tasks": ["record_id", "record_created_time", "Name", "Late"],
                "Tasks__Old": ["id", "parent_id", "x"],
            },
        }
        self.run_component([[rec(1, Name="a")]], state=state)
        header, rows = self.read_csv("Tasks")
        self.assertEqual(header, ["record_id", "record_created_time", "Name", "Late"])
        self.assertEqual(rows[0][header.index("Late")], "")
        out = self.read_state()
        self.assertEqual(out["tables_columns"]["Tasks"], header)
        self.assertEqual(out["tables_columns"]["Tasks__Old"], ["id", "parent_id", "x"])
        self.assertEqual(self.tables(), ["Tasks"])

    def test_state_columns_grow_never_shrink(self):
        state = {"tables_columns": {"Tasks": ["record_id", "Name"]}}
        self.run_component([[rec(1, Name="a", Other="o")]], state=state)
        header, _ = self.read_csv("Tasks")
        self.assertEqual(header, ["record_id", "Name", "record_created_time", "Other"])

    def test_empty_result(self):
        with mock.patch.object(logging, "warning") as warning:
            self.run_component([], state={"tables_columns": {"Tasks": ["record_id"]}})
        self.assertTrue(
            any("The result is empty!" in c.args[0] for c in warning.call_args_list)
        )
        self.assertEqual(self.tables(), [])
        out = self.read_state()
        self.assertEqual(out["tables_columns"], {"Tasks": ["record_id"]})
        self.assertIn("last_run", out)


class TestPrimaryKeyOrder(WritingTestCase):
    def test_child_pk_order_with_old_state_order(self):
        state = {
            "tables_columns": {
                "Tasks__Attachments": ["parent_id", "filename", "id", "url"]
            }
        }
        batch = [
            rec(
                1,
                Attachments=[
                    {"id": "a1", "url": "https://example.invalid/1", "filename": "f"}
                ],
            )
        ]
        modes = (
            {"KBC_DATA_TYPE_SUPPORT": "authoritative"},
            {
                "KBC_STACKID": "x",
                "KBC_DATA_TYPE_SUPPORT": "none",
                "KBC_PROJECT_FEATURE_GATES": "queuev2",
            },
        )
        for env in modes:
            self.run_component(
                [batch], state=state, env=env, destination={"table_name": "Tasks"}
            )
            header, rows = self.read_csv("Tasks__Attachments")
            self.assertEqual(header, ["id", "parent_id", "filename", "url"])
            self.assertEqual(len(rows), 1)
            manifest = self.read_manifest("Tasks__Attachments")
            self.assertEqual(self.manifest_primary_key(manifest), ["id", "parent_id"])
            self.assertEqual(
                self.read_state()["tables_columns"]["Tasks__Attachments"], header
            )


class TestOrder(WritingTestCase):
    batches = [
        [
            rec(
                1,
                Zeta="z",
                Alpha="a",
                Attachments=[{"id": "a1", "url": "u", "size": 1}],
            )
        ],
        [rec(2, Mid="m", Alpha="a")],
    ]

    def test_header_order(self):
        self.run_component(self.batches, destination={"table_name": "Tasks"})
        header, _ = self.read_csv("Tasks")
        self.assertEqual(
            header, ["record_id", "record_created_time", "Zeta", "Alpha", "Mid"]
        )
        child, _ = self.read_csv("Tasks__Attachments")
        self.assertEqual(child, ["id", "parent_id", "url", "size"])

    def test_same_bytes_with_different_hash_seeds(self):
        script = (
            "import sys, json, os, tempfile\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from component import OrderedElasticDictWriter\n"
            "p = os.path.join(tempfile.mkdtemp(), 'o.csv')\n"
            "w = OrderedElasticDictWriter(p, ['a'])\n"
            "w.writerow({'a': 1, 'q': 2, 'z': 3, 'm': 4, 'b': 5, 'k': 6})\n"
            "w.writeheader(); w.close()\n"
            "print(open(p).read())\n"
        )
        outputs = set()
        for seed in ("1", "2", "3", "4"):
            env = {**os.environ, "PYTHONHASHSEED": seed}
            res = subprocess.run(
                [sys.executable, "-c", script, SRC_DIR],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            outputs.add(res.stdout)
        self.assertEqual(len(outputs), 1)
        self.assertTrue(outputs.pop().startswith("a,q,z,m,b,k"))

    def test_library_private_api_still_used(self):
        # OrderedElasticDictWriter relies on this private method of the library
        self.assertTrue(
            callable(
                getattr(
                    OrderedElasticDictWriter.__mro__[1], "_update_complete_header", None
                )
            )
        )


if __name__ == "__main__":
    unittest.main()
