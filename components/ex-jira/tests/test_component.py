"""Tests of the logic that needs no Jira account: how Jira's data becomes rows and text."""

import csv
import json
import os
import tempfile
import unittest
from unittest import mock

from keboola.component import UserException

from component import JiraComponent
from result import JiraWriter


class TestComponent(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_dir = tmp.name
        os.makedirs(os.path.join(self.data_dir, "out", "tables"))
        env = mock.patch.dict(os.environ, {"KBC_DATADIR": self.data_dir})
        env.start()
        self.addCleanup(env.stop)

    def component(self, since="2024-01-01"):
        parameters = {
            "organization_id": "example",
            "username": "user@example.com",
            "#token": "dummy",
            "since": since,
            "datasets": ["issues", "comments"],
        }
        with open(os.path.join(self.data_dir, "config.json"), "w") as config:
            json.dump({"parameters": parameters}, config)
        return JiraComponent()

    def test_unknown_date_is_a_user_error(self):
        with self.assertRaisesRegex(UserException, 'Could not recognize date "not a date"'):
            self.component(since="not a date")

    def test_comment_keeps_mentions_and_internal_flag(self):
        comment = {
            "id": "10",
            "self": "https://example.atlassian.net/rest/api/3/issue/123/comment/10",
            "author": {"accountId": "a1", "displayName": "Author"},
            "created": "2024-01-02T00:00:00.000+0000",
            "updated": "2024-01-03T00:00:00.000+0000",
            "body": {
                "content": [
                    {
                        "type": "paragraph",
                        "content": [
                            {"type": "text", "text": "Please check "},
                            {"type": "mention", "attrs": {"text": "@Someone"}},
                        ],
                    }
                ]
            },
            "properties": [{"key": "sd.public.comment", "value": {"internal": True}}],
        }

        (row,) = self.component().parse_comments([comment])

        self.assertEqual("123", row["issue_id"])
        self.assertEqual("Please check @Someone", row["text"])
        self.assertFalse(row["public_visibility"])

    def test_description_becomes_plain_text(self):
        description = {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "First"},
                        {"type": "hardBreak"},
                        {"type": "inlineCard", "attrs": {"url": "https://example.com"}},
                    ],
                },
                {"type": "paragraph", "content": [{"type": "status", "attrs": {"text": "DONE"}}]},
            ],
        }

        self.assertEqual("First\nhttps://example.com\nDONE\n", self.component().parse_description(description))

    def test_table_rows_and_manifest(self):
        tables = os.path.join(self.data_dir, "out", "tables")
        writer = JiraWriter(tables, "organizations", incremental=True)
        writer.writerows(
            [
                {
                    "id": "1",
                    "name": 'Quote " and, comma',
                    "created": {"jira": "2024-01-02T00:00:00+0000"},
                    "_links": {"self": "https://example.atlassian.net/organization/1"},
                    "unknown": "dropped",
                }
            ]
        )
        writer.close()

        with open(os.path.join(tables, "organizations.csv"), newline="") as table:
            rows = list(csv.reader(table))
        with open(os.path.join(tables, "organizations.csv.manifest")) as manifest_file:
            manifest = json.load(manifest_file)

        self.assertEqual(
            [["1", 'Quote " and, comma', "2024-01-02T00:00:00+0000", "https://example.atlassian.net/organization/1"]],
            rows,
        )
        self.assertEqual(
            {"incremental": True, "primary_key": ["id"], "columns": ["id", "name", "created", "links"]}, manifest
        )


if __name__ == "__main__":
    unittest.main()
