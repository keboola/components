"""End-to-end run of the entrypoint against a local fake 2Performant API.

The component reads a real config.json, logs in, pages through the commissions with requests/urllib3 and writes the
output table and its manifest. The API address is fixed in src/lib/client.py, so the test points BASE_URL at the
local server before it runs src/main.py. On this Debian 9 image a library that needs a newer OpenSSL (for example
urllib3 2) fails at import, so the component would crash at start while the image still builds; this test catches
that and also checks that the requests and the output stay the same (CFTL-960)."""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src')
RUN = """import runpy, sys
sys.path.insert(0, sys.argv[1])
import lib.client
lib.client.BASE_URL = sys.argv[2]
# run it like the Docker CMD: no arguments (an argument would switch debug mode on)
sys.argv = [sys.argv[1] + '/main.py']
runpy.run_path(sys.argv[0], run_name='__main__')
"""

COMMISSION = {'id': 7, 'amount': '12.5', 'status': 'accepted', 'description': 'Order, "first"',
              'created_at': '2020-01-02T10:00:00.000+02:00', 'currency': 'RON', 'user_name': 'aff',
              'public_action_data': {'rate': '5', 'ad_type': 'quick', 'source_ip': '0.0.0.0'},
              'public_click_data': {'device_type': 'desktop'}, 'history': [{'step': 'a'}]}


class Fake2Performant(BaseHTTPRequestHandler):
    requests = []

    def _send(self, body, headers=()):
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        Fake2Performant.requests.append(('POST', self.path, json.loads(self.rfile.read(length).decode())))
        self._send({}, [('access-token', 'tok'), ('client', 'cli'), ('uid', 'user@example.com')])

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        auth = [self.headers.get(h) for h in ('access-token', 'client', 'uid')]
        Fake2Performant.requests.append(('GET', url.path, auth, query))
        self._send({'commissions': [COMMISSION] if query['page'] == ['1'] else []})

    def log_message(self, *args):
        pass


def read_tree(root):
    files = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            with open(path) as f:
                files[os.path.relpath(path, root)] = f.read()
    return files


class TestRun(unittest.TestCase):

    def test_run_writes_commissions(self):
        server = HTTPServer(('127.0.0.1', 0), Fake2Performant)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as data_dir:
                os.makedirs(os.path.join(data_dir, 'out', 'tables'))
                with open(os.path.join(data_dir, 'config.json'), 'w') as f:
                    json.dump({'storage': {}, 'image_parameters': {}, 'action': 'run', 'parameters': {
                        'username': 'user@example.com', '#password': 'test-password', 'monthsBack': 1,
                        'incremental': True}}, f)
                env = dict(os.environ, KBC_DATADIR=data_dir + '/')
                env.pop('KBC_LOGGER_ADDR', None)
                month_before = datetime.datetime.utcnow().strftime('%Y%m')
                proc = subprocess.run([sys.executable, '-u', '-c', RUN, SRC,
                                       'http://127.0.0.1:%d/' % server.server_port],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      universal_newlines=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                out = read_tree(os.path.join(data_dir, 'out', 'tables'))
                month_after = datetime.datetime.utcnow().strftime('%Y%m')
        finally:
            server.shutdown()
            server.server_close()
        # the component reads the clock itself: accept the month at start or at end of the run
        month = Fake2Performant.requests[1][3]['filter[date]'][0]
        self.assertIn(month, {month_before, month_after})
        self.assertEqual(Fake2Performant.requests, [
            ('POST', '/users/sign_in.json', {'user': {'email': 'user@example.com', 'password': 'test-password'}}),
            ('GET', '/advertiser/programs/default/commissions', ['tok', 'cli', 'user@example.com'],
             {'page': ['1'], 'filter[date]': [month]}),
            ('GET', '/advertiser/programs/default/commissions', ['tok', 'cli', 'user@example.com'],
             {'page': ['2'], 'filter[date]': [month]}),
        ])
        self.assertEqual(out, EXPECTED_OUT)


# Recorded from the released image kds-team.ex-2performant:0.1.5 with this test.
COLUMNS = ['id', 'actionid', 'user_id', 'amount', 'status', 'affrequest_id', 'description', 'created_at',
           'updated_at', 'reason', 'transaction_id', 'stats_tags', 'history', 'currency', 'working_currency_code',
           'program_id', 'registered_in_budget_lock', 'from_recruited', 'amount_in_working_currency', 'actiontype',
           'user_name', 'user_role', 'user_unique_code', 'user_login', 'user_avatar_url',
           'public_action_data_created_at', 'public_action_data_updated_at', 'public_action_data_rate',
           'public_action_data_amount', 'public_action_data_ad_type', 'public_action_data_ad_id',
           'public_action_data_source_ip', 'public_action_data_description',
           'public_action_data_working_currency_code', 'public_action_data_amount_in_working_currency',
           'public_click_data_created_at', 'public_click_data_source_ip', 'public_click_data_url',
           'public_click_data_redirect_to', 'public_click_data_device_type']
ROW = ['7', '', '', '12.5', 'accepted', '', 'Order, ""first""', '2020-01-02T10:00:00.000+02:00', '', '', '', '',
       '', 'RON', '', '', '', '', '', '', 'aff', '', '', '', '', '', '', '5', '', 'quick', '', '0.0.0.0', '', '', '',
       '', '', '', '', 'desktop']
EXPECTED_OUT = {
    'commissions.csv.manifest': '{"primary_key": ["id"], "incremental": true}',
    'commissions.csv': ','.join('"%s"' % c for c in COLUMNS) + '\n' + ','.join('"%s"' % v for v in ROW) + '\n',
}

if __name__ == '__main__':
    unittest.main()
