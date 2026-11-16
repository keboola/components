'''
Created on 12. 11. 2018

@author: esner
'''
import unittest
import mock
import os
from freezegun import freeze_time

from component import Component
from keboola.component.exceptions import UserException
from Pinterest.client import PinterestClient


class TestComponent(unittest.TestCase):

    # set global time to 2010-10-10 - affects functions like datetime.now()
    @freeze_time("2010-10-10")
    # set KBC_DATADIR env to non-existing dir
    @mock.patch.dict(os.environ, {'KBC_DATADIR': './non-existing-dir'})
    def test_run_no_cfg_fails(self):
        with self.assertRaises(ValueError):
            comp = Component()
            comp.run()


class TestTemplateReport(unittest.TestCase):

    def test_template_report_sends_time_range_as_query_params(self):
        client = PinterestClient.__new__(PinterestClient)
        client.client = mock.MagicMock()
        client.client._request_raw.return_value.json.return_value = {'token': 'abc'}
        time_range = {'start_date': '2025-01-01', 'end_date': '2025-01-31', 'granularity': 'DAY'}

        result = client.create_report_from_template('acc', 'tpl', time_range)

        self.assertEqual({'token': 'abc'}, result)
        _, kwargs = client.client._request_raw.call_args
        self.assertEqual(time_range, kwargs['params'])
        self.assertNotIn('json', kwargs)

    def test_missing_time_range_raises_user_exception(self):
        comp = Component.__new__(Component)
        comp.cfg = mock.MagicMock()
        comp.cfg.time_range.date_from = ''
        comp.cfg.time_range.date_to = 'today'
        with self.assertRaises(UserException):
            comp._prepare_dates_from_to()

    def test_unparsable_time_range_raises_user_exception(self):
        comp = Component.__new__(Component)
        comp.cfg = mock.MagicMock()
        comp.cfg.time_range.date_from = 'not a date'
        comp.cfg.time_range.date_to = 'today'
        with self.assertRaises(UserException):
            comp._prepare_dates_from_to()


if __name__ == "__main__":
    # import sys;sys.argv = ['', 'Test.testName']
    unittest.main()
