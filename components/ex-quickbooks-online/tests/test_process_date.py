"""Tests for ``Component.process_date``: the report date settings accepted by the component."""

import os
import sys
import unittest

from freezegun import freeze_time

# The component uses flat imports (``from client import ...``); put ``src`` on the path.
SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC_DIR)

from component import Component  # noqa: E402
from keboola.component.exceptions import UserException  # noqa: E402


@freeze_time("2026-12-03 10:00:00")
class TestProcessDate(unittest.TestCase):
    def test_empty_stays_empty(self):
        self.assertIsNone(Component.process_date(""))
        self.assertIsNone(Component.process_date(None))

    def test_iso_date_is_returned_unchanged(self):
        self.assertEqual("2026-10-23", Component.process_date("2026-10-23"))

    def test_previous_month_keywords(self):
        self.assertEqual("2026-11-01", Component.process_date("PrevMonthStart"))
        self.assertEqual("2026-11-30", Component.process_date("PrevMonthEnd"))

    def test_relative_dates(self):
        self.assertEqual("2026-10-24", Component.process_date("40 days ago"))
        self.assertEqual("2026-12-03", Component.process_date("today"))
        self.assertEqual("2026-12-02", Component.process_date("yesterday"))
        self.assertEqual("2026-11-03", Component.process_date("1 month ago"))

    def test_invalid_date_raises_user_exception(self):
        with self.assertRaises(UserException):
            Component.process_date("not a date")
        with self.assertRaises(UserException):
            Component.process_date("2026-13-45")

    def test_invalid_numeric_date_is_not_reinterpreted(self):
        for value in ("2026-13-04", "13/04/2026", "2026-02-30"):
            with self.assertRaises(UserException):
                Component.process_date(value)


if __name__ == "__main__":
    unittest.main()
