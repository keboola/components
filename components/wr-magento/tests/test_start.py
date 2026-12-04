"""End-to-end run of the entrypoint against a local fake Magento API.

The component reads a real config.json and an input table, sends POST and PUT requests through requests/urllib3 and
writes result.csv. On this Debian 9 image a library that needs a newer OpenSSL (for example urllib3 2) fails at
import, so the component would crash at start while the image still builds; this test catches that and also checks
that the output table stays the same (CFTL-960)."""
import csv
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'main.py')


class FakeMagento(BaseHTTPRequestHandler):
    requests = []

    def _answer(self, code, body):
        length = int(self.headers.get('Content-Length', 0))
        FakeMagento.requests.append((self.command, self.path, self.headers.get('Authorization'),
                                     json.loads(self.rfile.read(length).decode())))
        payload = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        self._answer(200, {'id': 1})

    def do_PUT(self):
        self._answer(400, {'message': 'invalid'})

    def log_message(self, *args):
        pass


class TestRun(unittest.TestCase):

    def test_run_writes_request_results(self):
        server = HTTPServer(('127.0.0.1', 0), FakeMagento)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as data_dir:
                os.makedirs(os.path.join(data_dir, 'in', 'tables'))
                os.makedirs(os.path.join(data_dir, 'out', 'tables'))
                with open(os.path.join(data_dir, 'config.json'), 'w') as f:
                    json.dump({'storage': {}, 'image_parameters': {}, 'action': 'run',
                               'parameters': {'api_url': 'http://127.0.0.1:%d/' % server.server_port,
                                              '#token': 'test-token'}}, f)
                with open(os.path.join(data_dir, 'in', 'tables', 'calls.csv'), 'w', newline='') as f:
                    w = csv.writer(f)
                    w.writerow(['endpoint', 'method', 'data'])
                    w.writerow(['/V1/products', 'POST', '{"sku": "a"}'])
                    w.writerow(['V1/products/a', 'PUT', '{"price": 1}'])
                    w.writerow(['V1/products', 'GET', '{}'])
                    w.writerow(['V1/products', 'POST', 'not json'])
                env = dict(os.environ, KBC_DATADIR=data_dir + '/')
                env.pop('KBC_LOGGER_ADDR', None)
                proc = subprocess.run([sys.executable, '-u', MAIN], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                with open(os.path.join(data_dir, 'out', 'tables', 'result.csv')) as f:
                    rows = [{k: r[k] for k in ('endpoint', 'method', 'request_status', 'request_message',
                                               'request_code')} for r in csv.DictReader(f)]
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(FakeMagento.requests, [
            ('POST', '/rest/V1/products', 'Bearer test-token', {'sku': 'a'}),
            ('PUT', '/rest/V1/products/a', 'Bearer test-token', {'price': 1}),
        ])
        self.assertEqual(rows[0], {'endpoint': '/V1/products', 'method': 'POST', 'request_status': 'REQUEST_OK',
                                   'request_message': '{"id": 1}', 'request_code': '200'})
        self.assertEqual(rows[1], {'endpoint': 'V1/products/a', 'method': 'PUT', 'request_status': 'REQUEST_ERROR',
                                   'request_message': '{"message": "invalid"}', 'request_code': '400'})
        self.assertEqual(rows[2]['request_status'], 'METHOD_ERROR')
        self.assertEqual(rows[3]['request_status'], 'JSON_ERROR')
        self.assertEqual(len(rows), 4)


if __name__ == '__main__':
    unittest.main()
