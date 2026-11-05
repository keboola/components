'''
Created on 12. 11. 2018

@author: esner
'''
import unittest
import mock
import os
import requests
from freezegun import freeze_time

from component import Component


class TestComponent(unittest.TestCase):

    # set global time to 2010-10-10 - affects functions like datetime.now()
    @freeze_time("2010-10-10")
    # set KBC_DATADIR env to non-existing dir
    @mock.patch.dict(os.environ, {'KBC_DATADIR': './non-existing-dir'})
    def test_run_no_cfg_fails(self):
        with self.assertRaises(ValueError):
            comp = Component()
            comp.run()


class TestNativeTableDefinition(unittest.TestCase):

    DEFINITION = {
        'description': 'Native table text',
        'columns': [
            {'name': 'id', 'definition': {'description': 'Native column text'}},
            {'name': 'note', 'definition': {}},
            {'name': 'amount', 'definition': {'type': 'FLOAT', 'description': ''}},
        ],
    }

    TABLE = {
        'id': 'in.c-main.orders', 'name': 'orders', 'transactional': False, 'primaryKey': ['id'],
        'indexedColumns': [], 'created': 'c', 'lastImportDate': 'i', 'lastChangeDate': 'l', 'rowsCount': 1,
        'dataSizeBytes': 2, 'isAlias': False, 'isAliasable': True, 'attributes': [], 'columns': ['id', 'note'],
        # legacy metadata must not be read
        'metadata': [{'key': 'KBC.description', 'value': 'stale table text'}],
        'columnMetadata': {'id': [{'key': 'KBC.description', 'value': 'stale column text'}]},
    }

    @staticmethod
    def _page(items, next_url):
        response = mock.Mock()
        response.json.return_value = {'data': items, 'links': {'next': next_url}}
        return response

    def test_export_row_uses_native_description_and_documented_columns(self):
        comp = Component.__new__(Component)
        rows = comp.get_all_table_details_data(self.TABLE, 'proj', 'us-east-1', self.DEFINITION)
        self.assertEqual(1, len(rows))
        self.assertEqual('Native table text', rows[0]['description'])
        self.assertEqual('id', rows[0]['documented_columns'])

    def test_export_row_without_native_description(self):
        comp = Component.__new__(Component)
        rows = comp.get_all_table_details_data(self.TABLE, 'proj', 'us-east-1', {'columns': []})
        self.assertIsNone(rows[0]['description'])
        self.assertEqual('', rows[0]['documented_columns'])

    @mock.patch('component.requests.get')
    def test_list_table_definitions_follows_pagination(self, get):
        next_url = ('https://connection.keboola.com/v2/storage/branch/default/table-list'
                    '?include=definition&page[limit]=1&page[after]=abc')
        get.side_effect = [
            self._page([{'id': 'in.c-main.a', 'definition': self.DEFINITION}], next_url),
            self._page([{'id': 'in.c-main.b', 'definition': None}], None),
        ]
        comp = Component.__new__(Component)
        result = comp.list_table_definitions('https://connection.keboola.com', 'token')
        self.assertEqual({'in.c-main.a': self.DEFINITION}, result)
        urls = [c[0][0] for c in get.call_args_list]
        self.assertEqual([
            'https://connection.keboola.com/v2/storage/branch/default/table-list?include=definition',
            'https://connection.keboola.com/v2/storage/branch/default/table-list'
            '?include=definition&page[limit]=1&page[after]=abc',
        ], urls)

    def test_table_without_list_definition_is_read_from_detail(self):
        tb = mock.Mock()
        tb.detail.return_value = {'definition': self.DEFINITION}
        comp = Component.__new__(Component)
        self.assertEqual(self.DEFINITION, comp.get_table_definition(tb, {}, 'in.c-main.b'))
        tb.detail.assert_called_once_with('in.c-main.b')
        tb.detail.reset_mock()
        self.assertEqual({'x': 1}, comp.get_table_definition(tb, {'in.c-main.a': {'x': 1}}, 'in.c-main.a'))
        tb.detail.assert_not_called()

    def test_table_deleted_before_detail_has_no_definition(self):
        tb = mock.Mock()
        response = mock.Mock(status_code=404)
        tb.detail.side_effect = requests.HTTPError(response=response)
        comp = Component.__new__(Component)
        self.assertEqual({}, comp.get_table_definition(tb, {}, 'in.c-main.gone'))
        response.status_code = 500
        with self.assertRaises(requests.HTTPError):
            comp.get_table_definition(tb, {}, 'in.c-main.gone')


if __name__ == "__main__":
    # import sys;sys.argv = ['', 'Test.testName']
    unittest.main()
