"""End-to-end run of the entrypoint against a local fake Bubble.io Data API.

The component reads a real config.json, pages through the API with requests/urllib3, parses dates with dateparser
and writes the output table and its manifest. On this Debian 9 image a library that needs a newer OpenSSL (for
example urllib3 2) fails at import, so the component would crash at start while the image still builds; this test
catches that and also checks that the requests and the output stay the same (CFTL-960)."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'component.py')

PAGE = [
    {'_id': 'a1', '_type': 'order', 'Creator': 'u1', 'Created Date': '2020-01-02T10:00:00.000Z',
     'Modified Date': '2020-01-03T10:00:00.000Z', 'Name': 'First', 'Amount': 10},
    {'_id': 'a2', '_type': 'order', 'Created Date': '2020-01-04T10:00:00.000Z',
     'Modified Date': '2020-01-05T10:00:00.000Z', 'Name': 'Second, "quoted"'},
]


class FakeBubble(BaseHTTPRequestHandler):
    requests = []

    def do_GET(self):
        url = urlparse(self.path)
        FakeBubble.requests.append((url.path, self.headers.get('Authorization'), parse_qs(url.query)))
        payload = json.dumps({'response': {'cursor': 0, 'results': PAGE, 'remaining': 0, 'count': 2}}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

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

    def test_run_writes_table_and_manifest(self):
        server = HTTPServer(('127.0.0.1', 0), FakeBubble)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as data_dir:
                os.makedirs(os.path.join(data_dir, 'out', 'tables'))
                with open(os.path.join(data_dir, 'config.json'), 'w') as f:
                    json.dump({'storage': {}, 'image_parameters': {}, 'action': 'run', 'parameters': {
                        'api_url': 'http://127.0.0.1:%d/api/1.1/obj' % server.server_port,
                        '#api_token': 'test-token', 'period_from': '2020-01-01', 'period_to': '2020-02-01',
                        'endpoints': [{'name': 'order', 'fields': '"Name", "Amount"', 'incremental': 1}]}}, f)
                env = dict(os.environ, KBC_DATADIR=data_dir + '/')
                env.pop('KBC_LOGGER_ADDR', None)
                proc = subprocess.run([sys.executable, '-u', MAIN], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                out = read_tree(os.path.join(data_dir, 'out', 'tables'))
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(FakeBubble.requests, EXPECTED_REQUESTS)
        self.assertEqual(out, EXPECTED_OUT)


# Recorded from the released image kds-team.ex-bubble-io:1.0.0 with this test.
EXPECTED_REQUESTS = [('/api/1.1/obj/order', 'Bearer test-token', {
    'cursor': ['0'], 'limit': ['100'], 'sort_field': ['Modified Date'],
    'constraints': ['[{"key": "Modified Date", "constraint_type": "greater than", "value": "2020-01-01T00:00:00.000"}, '
                    '{"key": "Modified Date", "constraint_type": "less than", "value": "2020-02-01T00:00:00.000"}]']})]
EXPECTED_OUT = {
    'order.manifest': '{"primary_key": ["bubbleinternal_id"], "columns": ["Amount", "Created Date", "Creator", '
                      '"Modified Date", "Name", "bubbleinternal_id", "bubbleinternal_type"], "incremental": true}',
    'order/order.csv': '10,2020-01-02T10:00:00.000Z,u1,2020-01-03T10:00:00.000Z,First,a1,order\n'
                       ',2020-01-04T10:00:00.000Z,,2020-01-05T10:00:00.000Z,"Second, ""quoted""",a2,order\n',
}

if __name__ == '__main__':
    unittest.main()
