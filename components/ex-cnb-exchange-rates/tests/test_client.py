import json
import os
import tempfile
import unittest
from datetime import date
from unittest import mock
from urllib.parse import parse_qs, urlparse

import requests
from freezegun import freeze_time
from keboola.component.exceptions import UserException

from client.client import CNBRatesClient, CNBRatesClientException, MAX_TRIES
from component import Component

FRIDAY = date(2026, 12, 11)
SUNDAY = date(2026, 12, 13)
MONDAY = date(2026, 12, 14)

# Raw text, because the trailing zeros of the rates matter.
FRIDAY_BODY = (
    '{"rates":['
    '{"validFor":"2026-12-11","order":238,"country":"Čína","currency":"žen-min-pi","amount":1,'
    '"currencyCode":"CNY","rate":3.390},'
    '{"validFor":"2026-12-11","order":238,"country":"EMU","currency":"euro","amount":1,'
    '"currencyCode":"EUR","rate":24.495},'
    '{"validFor":"2026-12-11","order":238,"country":"Japonsko","currency":"jen","amount":100,'
    '"currencyCode":"JPY","rate":14.048},'
    '{"validFor":"2026-12-11","order":238,"country":"Maďarsko","currency":"forint","amount":100,'
    '"currencyCode":"HUF","rate":6.651}'
    ']}'
)


def response(body=FRIDAY_BODY, status=200):
    res = requests.Response()
    res.status_code = status
    res._content = body.encode('utf-8')
    res.encoding = 'utf-8'
    return res


class ClientTestCase(unittest.TestCase):
    def setUp(self):
        send_patch = mock.patch('requests.adapters.HTTPAdapter.send', return_value=response())
        sleep_patch = mock.patch('backoff._sync.time.sleep')
        self.send = send_patch.start()
        self.sleep = sleep_patch.start()
        self.addCleanup(send_patch.stop)
        self.addCleanup(sleep_patch.stop)


class TestGetRates(ClientTestCase):
    def get_rates(self, dt, today=MONDAY, current_as_today=True, currencies=None):
        return CNBRatesClient().get_rates([dt], today, current_as_today, currencies)

    def test_normal_day_rows_and_request(self):
        rows = self.get_rates(FRIDAY)

        self.assertEqual(rows, [
            ['2026-12-11', 'Čína', 'žen-min-pi', '1', 'CNY', '3.390'],
            ['2026-12-11', 'EMU', 'euro', '1', 'EUR', '24.495'],
            ['2026-12-11', 'Japonsko', 'jen', '100', 'JPY', '14.048'],
            ['2026-12-11', 'Maďarsko', 'forint', '100', 'HUF', '6.651'],
        ])
        url = urlparse(self.send.call_args.args[0].url)
        self.assertEqual((url.scheme, url.netloc, url.path), ('https', 'api.cnb.cz', '/cnbapi/exrates/daily'))
        self.assertEqual(parse_qs(url.query), {'date': ['2026-12-11'], 'lang': ['CZ']})

    def test_weekend_keeps_requested_date(self):
        for current_as_today in (True, False):
            with self.subTest(current_as_today=current_as_today):
                rows = self.get_rates(SUNDAY, current_as_today=current_as_today)
                self.assertEqual({row[0] for row in rows}, {'2026-12-13'})

    def test_today_as_current_uses_requested_date(self):
        self.assertEqual({row[0] for row in self.get_rates(MONDAY)}, {'2026-12-14'})

    def test_today_not_as_current_uses_valid_for(self):
        rows = self.get_rates(MONDAY, current_as_today=False)
        self.assertEqual({row[0] for row in rows}, {'2026-12-11'})

    def test_currency_filter(self):
        rows = self.get_rates(FRIDAY, currencies=['HUF', 'EUR'])
        self.assertEqual([row[4] for row in rows], ['EUR', 'HUF'])

    def test_date_without_rates(self):
        self.send.return_value = response('{"rates":[]}')
        self.assertEqual(self.get_rates(date(1990, 12, 31)), [])


class TestErrorHandling(ClientTestCase):
    def test_recovers_after_transient_errors(self):
        self.send.side_effect = [requests.ConnectTimeout('timed out'), response('', 503), response()]
        self.assertEqual(len(CNBRatesClient().get_daily_rates(FRIDAY)), 4)
        self.assertEqual(self.send.call_count, 3)

    def test_retries_then_raises_client_exception(self):
        failures = {
            'connect timeout': {'side_effect': requests.ConnectTimeout('timed out')},
            'read timeout': {'side_effect': requests.ReadTimeout('timed out')},
            'connection error': {'side_effect': requests.ConnectionError('refused')},
            'server error': {'return_value': response('', 500)},
            'client error': {'return_value': response('{"errorCode":"VALIDATION_ERROR"}', 400)},
            'not json': {'return_value': response('<html>chyba serveru</html>')},
            'unexpected json': {'return_value': response('[]')},
        }
        for name, behaviour in failures.items():
            with self.subTest(name):
                self.send.reset_mock(return_value=True, side_effect=True)
                self.send.configure_mock(**behaviour)
                with self.assertRaises(CNBRatesClientException):
                    CNBRatesClient().get_daily_rates(FRIDAY)
                self.assertEqual(self.send.call_count, MAX_TRIES)


class TestComponentRun(ClientTestCase):
    def run_component(self):
        with tempfile.TemporaryDirectory() as data_dir:
            os.makedirs(os.path.join(data_dir, 'out', 'tables'))
            config = {'parameters': {
                'currencies': {'selected_currencies': ['EUR']},
                'destination': {'file_name': 'rates', 'incremental': 'incremental_load'},
                'date_settings': {'dates': 'Current day (currently declared rates)', 'current_as_today': False},
            }}
            with open(os.path.join(data_dir, 'config.json'), 'w') as config_file:
                json.dump(config, config_file)
            with mock.patch.dict(os.environ, {'KBC_DATADIR': data_dir}), mock.patch('sys.argv', ['component.py']):
                Component().run()
            tables = os.path.join(data_dir, 'out', 'tables')
            with open(os.path.join(tables, 'rates.csv'), newline='', encoding='utf-8') as table:
                content = table.read()
            with open(os.path.join(tables, 'rates.csv.manifest')) as manifest:
                return content, json.load(manifest)

    @freeze_time('2026-12-14 08:00:00')
    def test_output_table(self):
        content, manifest = self.run_component()
        self.assertEqual(
            content,
            'date,country,currency,amount,code,rate\r\n2026-12-11,EMU,euro,1,EUR,24.495\r\n'
        )
        self.assertTrue(manifest['incremental'])
        self.assertEqual(manifest['primary_key'], ['date', 'code'])

    @freeze_time('2026-12-14 08:00:00')
    def test_unreachable_api_is_user_error(self):
        self.send.side_effect = requests.ConnectTimeout('timed out')
        with self.assertRaisesRegex(UserException, r'^Unable to reach CNB API \(api\.cnb\.cz\): timed out$'):
            self.run_component()
        self.assertEqual(self.send.call_count, MAX_TRIES)


if __name__ == '__main__':
    unittest.main()
