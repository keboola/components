"""
Created on 12. 11. 2018

@author: esner
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from freezegun import freeze_time
from keboola.component import UserException

from component import Component


class TestComponent(unittest.TestCase):
    # set global time to 2010-10-10 - affects functions like datetime.now()
    @freeze_time("2010-10-10")
    # set KBC_DATADIR env to non-existing dir
    @mock.patch.dict(os.environ, {"KBC_DATADIR": "./non-existing-dir"})
    def test_run_no_cfg_fails(self):
        with self.assertRaises(ValueError):
            comp = Component()
            comp.run()


class TestContextFunctionReplacement(unittest.TestCase):
    """The supported context placeholders must keep resolving exactly as before, and an unresolvable
    replacement string must fail as a UserException (exit 1) rather than an internal error (exit 2)."""

    def _component_with_params(self, params: dict) -> Component:
        """Build a Component backed by a throwaway data dir holding the given parameters."""
        data_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, data_dir, ignore_errors=True)
        (data_dir / "in" / "files").mkdir(parents=True)
        (data_dir / "out" / "files").mkdir(parents=True)
        (data_dir / "config.json").write_text(json.dumps({"parameters": params}))

        with mock.patch.dict(os.environ, {"KBC_DATADIR": str(data_dir)}):
            return Component()

    @freeze_time("2010-10-10 01:02:03")
    def test_supported_placeholders_still_resolve(self):
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "$0_{date}_{time}_{timestamp}.csv"})

        self.assertEqual(
            "report_20101010_010203_20101010010203.csv",
            comp._replace_context_functions("report_{date}_{time}_{timestamp}.csv"),
        )

    @freeze_time("2010-10-10")
    def test_replacement_without_braces_is_untouched(self):
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "new_report.csv"})

        self.assertEqual("new_report.csv", comp._replace_context_functions("new_report.csv"))

    @freeze_time("2010-10-10")
    def test_escaped_braces_still_resolve(self):
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "report_{{date}}.csv"})

        self.assertEqual("report_{date}.csv", comp._replace_context_functions("report_{{date}}.csv"))

    @freeze_time("2010-10-10")
    def test_format_specifier_raises_user_exception(self):
        # a Java/ICU style date layout used as a format specifier - previously a bare ValueError -> exit 2
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "report_{date:yyyy_MM_dd}.csv"})

        with self.assertRaises(UserException) as ctx:
            comp._replace_context_functions("report_{date:yyyy_MM_dd}.csv")

        message = str(ctx.exception)
        self.assertIn("report_{date:yyyy_MM_dd}.csv", message)
        self.assertIn("yyyy_MM_dd", message)
        self.assertIn("{date}", message)

    @freeze_time("2010-10-10")
    def test_unknown_placeholder_raises_user_exception(self):
        # a Java/ICU style date layout used as a placeholder name - previously a bare KeyError -> exit 2
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "report_{yyyy_MM_dd}.csv"})

        for unknown in ("{yyyy_MM_dd}", "{yyyy}", "{year}", "{date_yyyy_MM_dd}", "{date|yyyy_MM_dd}"):
            with self.subTest(placeholder=unknown):
                with self.assertRaises(UserException) as ctx:
                    comp._replace_context_functions(f"report_{unknown}.csv")

                self.assertIn(f"unknown placeholder {unknown}", str(ctx.exception))

    @freeze_time("2010-10-10")
    def test_unbalanced_brace_raises_user_exception(self):
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "report_{.csv"})

        with self.assertRaises(UserException):
            comp._replace_context_functions("report_{.csv")

    @freeze_time("2010-10-10")
    def test_positional_placeholder_raises_user_exception(self):
        # previously a bare IndexError -> exit 2
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "report_{0}.csv"})

        with self.assertRaises(UserException):
            comp._replace_context_functions("report_{0}.csv")

    @freeze_time("2010-10-10")
    def test_get_new_name_surfaces_user_exception(self):
        """The failure reaches the caller as a UserException, so the entrypoint exits 1, not 2."""
        comp = self._component_with_params({"pattern": r".+\.csv", "replacement": "report_{date:yyyy_MM_dd}.csv"})

        with self.assertRaises(UserException):
            comp.get_new_name("report.csv")


if __name__ == "__main__":
    # import sys;sys.argv = ['', 'Test.testName']
    unittest.main()
