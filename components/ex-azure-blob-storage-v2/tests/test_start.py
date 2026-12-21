"""End-to-end run of the entrypoint against a local fake Azure Blob Storage.

The component reads a real config.json, signs requests with the account key (SharedKey), checks the account, walks
the blob hierarchy, filters by the file pattern, downloads the matching blob through azure-storage-blob and writes
the file and the state. The SDK builds https://<account>.<blob_domain>, so the test replaces ContainerClient with a
subclass that records that address and talks to the local server instead (same account and key), then runs
src/component.py. On this Debian 9 image a library that needs a newer OpenSSL (for example urllib3 2) fails at
import, so the component would crash at start while the image still builds; this test catches that and also checks
that the requests and the output stay the same (CFTL-960)."""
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
import azure.storage.blob

LOCAL_URL = sys.argv[2]


class LocalContainerClient(azure.storage.blob.ContainerClient):
    def __init__(self, account_url, container_name, credential=None, **kwargs):
        print('ACCOUNT_URL=' + account_url)
        # the SDK takes the account name from a *.blob.core.* host; give it explicitly for the local address
        credential = {'account_name': account_url.split('.')[0], 'account_key': credential}
        super().__init__(LOCAL_URL, container_name, credential=credential, **kwargs)


azure.storage.blob.ContainerClient = LocalContainerClient
# run it like the Docker CMD: no arguments (an argument would switch debug mode on)
sys.argv = [sys.argv[1] + '/component.py']
runpy.run_path(sys.argv[0], run_name='__main__')
"""

CONTENT = 'id,name\n1,Příliš žluťoučký\n2,"a, b"\n'.encode('utf-8')
BLOB = ('<Blob><Name>{name}</Name><Properties><Creation-Time>Wed, 01 Jan 2020 10:00:00 GMT</Creation-Time>'
        '<Last-Modified>Thu, 02 Jan 2020 10:00:00 GMT</Last-Modified><Etag>0x8D7</Etag>'
        '<Content-Length>{size}</Content-Length><Content-Type>text/csv</Content-Type><BlobType>BlockBlob</BlobType>'
        '<LeaseStatus>unlocked</LeaseStatus><LeaseState>available</LeaseState></Properties></Blob>')
LISTINGS = {
    'data': '<BlobPrefix><Name>data/</Name></BlobPrefix><BlobPrefix><Name>database/</Name></BlobPrefix>',
    'data/': (BLOB.format(name='data/a.csv', size=len(CONTENT)) + BLOB.format(name='data/b.txt', size=1)
              + '<BlobPrefix><Name>data/old/</Name></BlobPrefix>'),
}


class FakeBlobStorage(BaseHTTPRequestHandler):
    requests = []

    def _send(self, code, body=b'', headers=()):
        self.send_response(code)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('x-ms-version', '2019-12-12')
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        auth = self.headers.get('Authorization', '').split(':')[0]
        FakeBlobStorage.requests.append((url.path, query.get('comp'), query.get('prefix'), auth))
        if query.get('comp') == 'properties':
            self._send(200, headers=[('x-ms-sku-name', 'Standard_LRS'), ('x-ms-account-kind', 'StorageV2')])
        elif query.get('comp') == 'list':
            body = ('<?xml version="1.0" encoding="utf-8"?><EnumerationResults ServiceEndpoint="http://127.0.0.1/" '
                    'ContainerName="container"><Prefix>{}</Prefix><Delimiter>/</Delimiter><Blobs>{}</Blobs>'
                    '<NextMarker /></EnumerationResults>').format(query.get('prefix', ''),
                                                                  LISTINGS[query.get('prefix', '')])
            self._send(200, body.encode(), [('Content-Type', 'application/xml')])
        elif url.path == '/testacc/container/data/a.csv':
            self._send(206, CONTENT, [('Content-Range', 'bytes 0-%d/%d' % (len(CONTENT) - 1, len(CONTENT))),
                                      ('Content-Type', 'text/csv'), ('ETag', '"0x8D7"'),
                                      ('Last-Modified', 'Thu, 02 Jan 2020 10:00:00 GMT'),
                                      ('x-ms-blob-type', 'BlockBlob'),
                                      ('x-ms-creation-time', 'Wed, 01 Jan 2020 10:00:00 GMT')])
        else:
            self._send(404, headers=[('x-ms-error-code', 'BlobNotFound')])

    def log_message(self, *args):
        pass


def read_tree(root):
    files = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, 'rb') as f:
                files[os.path.relpath(path, root)] = f.read()
    return files


class TestRun(unittest.TestCase):

    def test_run_downloads_matching_blobs(self):
        server = HTTPServer(('127.0.0.1', 0), FakeBlobStorage)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as data_dir:
                os.makedirs(os.path.join(data_dir, 'out', 'files'))
                with open(os.path.join(data_dir, 'config.json'), 'w') as f:
                    json.dump({'storage': {}, 'image_parameters': {}, 'action': 'run', 'parameters': {
                        'account_name': 'testacc', '#account_key': 'dGVzdC1rZXktbm90LWEtc2VjcmV0',
                        'container_name': 'container',
                        'file': {'file_name': 'data/*.csv', 'new_files_only': True, 'add_timestamp': False}}}, f)
                env = dict(os.environ, KBC_DATADIR=data_dir + '/')
                env.pop('KBC_LOGGER_ADDR', None)
                proc = subprocess.run([sys.executable, '-u', '-c', RUN, SRC,
                                       'http://127.0.0.1:%d/testacc' % server.server_port],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      universal_newlines=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                files = read_tree(os.path.join(data_dir, 'out', 'files'))
                with open(os.path.join(data_dir, 'out', 'state.json')) as f:
                    state = json.load(f)
        finally:
            server.shutdown()
            server.server_close()
        self.assertIn('ACCOUNT_URL=testacc.blob.core.windows.net\n', proc.stdout)
        self.assertEqual(FakeBlobStorage.requests, [
            ('/testacc/container', 'properties', None, 'SharedKey testacc'),
            ('/testacc/container', 'list', 'data', 'SharedKey testacc'),
            ('/testacc/container', 'list', 'data/', 'SharedKey testacc'),
            ('/testacc/container/data/a.csv', None, None, 'SharedKey testacc'),
        ])
        self.assertEqual(files, {'0_data_a.csv': CONTENT})
        self.assertEqual(list(state), ['lastRunTimestamp'])
        self.assertIsInstance(state['lastRunTimestamp'], int)


if __name__ == '__main__':
    unittest.main()
