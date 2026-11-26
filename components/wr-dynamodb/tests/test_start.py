"""End-to-end run of the entrypoint against a local fake DynamoDB API.

The component reads a real config.json and an input table, reads the table schema with DescribeTable and writes the
rows with BatchWriteItem through boto3/botocore/urllib3. boto3 always calls the AWS address, so the test passes
endpoint_url to boto3.resource before it runs src/component.py. On this Debian 9 image a library that needs a newer
OpenSSL (for example urllib3 2) fails at import, so the component would crash at start while the image still builds;
this test catches that and also checks that the written items stay the same (CFTL-960)."""
import base64
import csv
import gzip
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src')
RUN = """import functools, runpy, sys
import boto3
boto3.resource = functools.partial(boto3.resource, endpoint_url=sys.argv[2])
# run it like the Docker CMD: no arguments (an argument would switch debug mode on)
sys.argv = [sys.argv[1] + '/component.py']
runpy.run_path(sys.argv[0], run_name='__main__')
"""

TABLE = {'TableName': 'items', 'TableStatus': 'ACTIVE',
         'KeySchema': [{'AttributeName': 'id', 'KeyType': 'HASH'}],
         'AttributeDefinitions': [{'AttributeName': 'id', 'AttributeType': 'S'}]}


class FakeDynamoDB(BaseHTTPRequestHandler):
    requests = []

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        target = self.headers.get('X-Amz-Target')
        FakeDynamoDB.requests.append((target, self.headers.get('Authorization', '').split(' ')[0],
                                      json.loads(self.rfile.read(length).decode())))
        if target == 'DynamoDB_20120810.DescribeTable':
            body = {'Table': TABLE}
        else:
            body = {'UnprocessedItems': {}}
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/x-amz-json-1.0')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


class TestRun(unittest.TestCase):

    def test_run_writes_items(self):
        server = HTTPServer(('127.0.0.1', 0), FakeDynamoDB)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as data_dir:
                tables = os.path.join(data_dir, 'in', 'tables')
                os.makedirs(tables)
                csv_path = os.path.join(tables, 'items.csv')
                with open(os.path.join(data_dir, 'config.json'), 'w') as f:
                    json.dump({'storage': {'input': {'tables': [{'source': 'in.c-test.items',
                                                                 'destination': 'items.csv'}]}},
                               'image_parameters': {}, 'action': 'run',
                               'parameters': {'access_key_id': 'test-key-id', '#access_key_secret': 'test-secret',
                                              'region': 'eu-west-1', 'table_name': 'items',
                                              'column_config': [{'name': 'id', 'type': 'scalar'},
                                                                {'name': 'tags', 'type': 'set'},
                                                                {'name': 'meta', 'type': 'object'},
                                                                {'name': 'body', 'type': 'gzip'}]}}, f)
                with open(csv_path, 'w', newline='') as f:
                    w = csv.writer(f, lineterminator='\n')
                    w.writerow(['id', 'tags', 'meta', 'body'])
                    w.writerow(['1', "{'a', 'b'}", "{'n': 1, 'l': [1, 'x']}", 'hello'])
                    w.writerow(['2', "{'c'}", '{}', 'world, "quoted"'])
                with open(csv_path + '.manifest', 'w') as f:
                    json.dump({'id': 'in.c-test.items', 'columns': ['id', 'tags', 'meta', 'body']}, f)
                env = dict(os.environ, KBC_DATADIR=data_dir + '/')
                for name in ('KBC_LOGGER_ADDR', 'AWS_PROFILE', 'AWS_CONFIG_FILE', 'AWS_SHARED_CREDENTIALS_FILE',
                             'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN',
                             'HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
                    env.pop(name, None)
                proc = subprocess.run([sys.executable, '-c', RUN, SRC, 'http://127.0.0.1:%d' % server.server_port],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      universal_newlines=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout)
        finally:
            server.shutdown()
            server.server_close()
        targets = [(target, auth) for target, auth, _ in FakeDynamoDB.requests]
        self.assertEqual(targets, [('DynamoDB_20120810.DescribeTable', 'AWS4-HMAC-SHA256'),
                                   ('DynamoDB_20120810.BatchWriteItem', 'AWS4-HMAC-SHA256')])
        self.assertEqual(FakeDynamoDB.requests[0][2], {'TableName': 'items'})
        items = [request['PutRequest']['Item'] for request in FakeDynamoDB.requests[1][2]['RequestItems']['items']]
        # set order and gzip header bytes (mtime) vary between runs, so compare them after normalising
        for item in items:
            item['tags']['SS'].sort()
            item['body'] = gzip.decompress(base64.b64decode(item['body']['B'])).decode()
        self.assertEqual(items, [
            {'id': {'S': '1'}, 'tags': {'SS': ['a', 'b']},
             'meta': {'M': {'n': {'N': '1'}, 'l': {'L': [{'N': '1'}, {'S': 'x'}]}}}, 'body': 'hello'},
            {'id': {'S': '2'}, 'tags': {'SS': ['c']}, 'meta': {'M': {}}, 'body': 'world, "quoted"'},
        ])


if __name__ == '__main__':
    unittest.main()
