"""End-to-end run of the entrypoint against a local fake CEB Business Connector (SOAP over HTTPS).

The component reads a real config.json, writes the client certificate, calls GetDownloadFileList_v2 through zeep
over HTTPS with that client certificate, downloads the statement and parses it into output tables. The test makes
a throwaway server and client certificate with openssl, runs a local HTTPS server that requires the client
certificate, and points the service address at it before it runs src/component.py (the address is fixed in
src/ceb/client.py; the 60 s pause between requests is skipped). On this Debian 9 image a library that needs a
newer OpenSSL (for example urllib3 2) fails at import, so the component would crash at start while the image still
builds; this test catches that and also checks that the requests and the output stay the same (CFTL-960)."""
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src')
RUN = """import runpy, sys, types
sys.path.insert(0, sys.argv[1])
import ceb.client
ceb.client.Client.PRODUCTION_SERVICE_URL = sys.argv[2]
ceb.client.time = types.SimpleNamespace(sleep=lambda seconds: None)
# run it like the Docker CMD: no arguments (an argument would switch debug mode on)
sys.argv = [sys.argv[1] + '/component.py']
runpy.run_path(sys.argv[0], run_name='__main__')
"""

HEADER_FIELDS = ['123456789/0300', 'CZK', 'Test account', '12', '2020', '01.01.2020', '1000,00', '31.01.2020',
                 '1500,50', '-100,00', '600,50', '0,10', '0,10', 'M']
ITEM_FIELDS = ['1', 'T1', 'ref-k', 'ref-b', '15.01.2020', '600,50', 'CZK', '1', '1600,50', 'Příchozí platba',
               'Nájemné, "leden"', '1', '0001', '15.01.2020', '15.01.2020', '+', '600,50', 'CZK', '', 'D', '0100',
               '', '1234', '0308', '987654/0100', 'Žluťoučký kůň', '', '', 'zprava', '', '', '', 'Ulice 1', 'Praha',
               '', '', '', '', '', '', 'IB']
STATEMENT = ('HLAVA|' + '|'.join(HEADER_FIELDS) + '|\r\n'
             + 'UC_POLOZKA|' + '|'.join(ITEM_FIELDS) + '|\r\n'
             + 'NEUC_POLOZKA|0,10|01.01.2020|\r\n').encode('windows-1250')

FILE_LIST = """<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>
<GetDownloadFileListResponse_v2 xmlns="http://ceb-bc.csob.cz/CEBBCWS/GetDownloadFileList_v2">
<QueryTimestamp>2020-02-01T10:00:00</QueryTimestamp>
<FileList>
<FileDetail><Url>https://127.0.0.1:{port}/files/1.TXT</Url><Filename>VYPIS 2020:01.TXT</Filename><Type>VYPIS</Type>
<CreationDateTime>2020-02-01T09:00:00</CreationDateTime><Size>{size}</Size><Status>D</Status></FileDetail>
<FileDetail><Url>https://127.0.0.1:{port}/files/2.TXT</Url><Filename>AVIZO_1.TXT</Filename><Type>AVIZO</Type>
<CreationDateTime>2020-02-01T09:00:00</CreationDateTime><Size>1</Size><Status>D</Status></FileDetail>
</FileList>
<TicketId>ticket-1</TicketId>
</GetDownloadFileListResponse_v2></s:Body></s:Envelope>"""


class FakeCeb(BaseHTTPRequestHandler):
    requests = []

    def _send(self, content_type, payload):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode()
        fields = dict(re.findall(r'<(?:\w+:)?(ContractNumber|FileType|CreatedAfter)>([^<]*)<', body))
        FakeCeb.requests.append(('POST', self.path, self.headers.get('SOAPAction'), fields,
                                 self.connection.getpeercert()['subject']))
        payload = FILE_LIST.format(port=self.server.server_port, size=len(STATEMENT)).encode()
        self._send('text/xml; charset=utf-8', payload)

    def do_GET(self):
        FakeCeb.requests.append(('GET', self.path, None, None, self.connection.getpeercert()['subject']))
        self._send('application/octet-stream', STATEMENT)

    def log_message(self, *args):
        pass


def make_cert(folder, name, cn, extensions=''):
    cfg = os.path.join(folder, name + '.cnf')
    with open(cfg, 'w') as f:
        f.write('[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=%s\n[ext]\n%s\n' % (cn, extensions))
    key, crt = os.path.join(folder, name + '.key'), os.path.join(folder, name + '.crt')
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1', '-keyout', key,
                    '-out', crt, '-config', cfg, '-extensions', 'ext'], check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    return key, crt


def read_tree(root):
    files = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, encoding='utf-8') as f:
                files[os.path.relpath(path, root)] = f.read()
    return files


class TestRun(unittest.TestCase):

    def test_run_downloads_and_parses_statement(self):
        with tempfile.TemporaryDirectory() as certs, tempfile.TemporaryDirectory() as data_dir:
            server_key, server_crt = make_cert(certs, 'server', '127.0.0.1', 'subjectAltName=IP:127.0.0.1')
            client_key, client_crt = make_cert(certs, 'client', 'test-client')
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(server_crt, server_key)
            context.load_verify_locations(client_crt)
            context.verify_mode = ssl.CERT_REQUIRED
            server = HTTPServer(('127.0.0.1', 0), FakeCeb)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with open(client_crt) as c, open(client_key) as k:
                    client_pem = c.read() + k.read()
                os.makedirs(os.path.join(data_dir, 'out', 'tables'))
                with open(os.path.join(data_dir, 'config.json'), 'w') as f:
                    json.dump({'storage': {}, 'image_parameters': {}, 'action': 'run', 'parameters': {
                        'contract_nr': '123456', '#cert': client_pem, 'period_from': '2020-01-01'}}, f)
                env = dict(os.environ, KBC_DATADIR=data_dir + '/', REQUESTS_CA_BUNDLE=server_crt)
                env.pop('KBC_LOGGER_ADDR', None)
                proc = subprocess.run([sys.executable, '-u', '-c', RUN, SRC, '127.0.0.1:%d' % server.server_port],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      universal_newlines=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                out = read_tree(os.path.join(data_dir, 'out', 'tables'))
                self.assertFalse(os.path.exists(os.path.join(data_dir, 'crt', 'cag.pem')))
            finally:
                server.shutdown()
                server.server_close()
        client = ((('commonName', 'test-client'),),)
        self.assertEqual(FakeCeb.requests, [
            ('POST', '/cebbc/api', '"GetDownloadFileList_v2"',
             {'ContractNumber': '123456', 'FileType': 'VYPIS', 'CreatedAfter': '2020-01-01T00:00:00'}, client),
            ('GET', '/files/1.TXT', None, None, client),
        ])
        self.assertEqual(out, EXPECTED_OUT)


# Recorded from the released image kds-team.ex-csob-ceb:0.2.0 with this test.
EXPECTED_OUT = {
    'vypis-data.manifest': (
        '{"destination": "vypis-data", "primary_key": ["STATS_PK", "DATUM_START", "DATUM_END", "TYP_TRANSAKCE'
        '", "TRACE_ID"], "columns": ["TYP_TRANSAKCE", "TRACE_ID", "REF_KLIENT", "REF_BANKA", "DATUM_ODUCT", "'
        'CASTKA_PLATBY", "MENA_PLATBY", "KURZ", "ZUSTATEK", "POPIS_POLOZKY", "POZNAMKA", "POR_CISLO", "OPER_K'
        'OD", "DATUM_SPLAT", "DATUM_ZAUCT", "ZNAMENKO", "CASTKA", "MENA", "CISLO_SEKU", "DOM_ZAHR", "KOD_BANK'
        'Y", "SS", "VS", "KS", "CISLO_PROTIUCTU", "NAZEV_PROTIUCTU", "SS_PLATCE", "VS_PLATCE", "ZPRAVA_PRIJEM'
        'CI1", "ZPRAVA_PRIJEMCI2", "ZPRAVA_PRIJEMCI3", "ZPRAVA_PRIJEMCI4", "ADRESA1", "ADRESA2", "ADRESA3", "'
        'ADRESA4", "ZPRAVA_PLATCI1", "ZPRAVA_PLATCI2", "ZPRAVA_PLATCI3", "ZPRAVA_PLATCI4", "KANAL", "STATS_PK'
        '", "DATUM_START", "DATUM_END"], "incremental": true}'),
    'vypis-data/upd_VYPIS2020_01.TXT-data.csv': (
        '1,T1,ref-k,ref-b,15.01.2020,"600,50",CZK,1,"1600,50",Příchozí platba,"Nájemné, ""leden""",1,0001,15.'
        '01.2020,15.01.2020,+,"600,50",CZK,,D,0100,,1234,0308,987654/0100,Žluťoučký kůň,,,zprava,,,,Ulice 1,P'
        'raha,,,,,,,IB,175a0bd3fd7e901f6dc4542be29e2c81,01.01.2020,31.01.2020\n'),
    'vypis-neuc-data.manifest': (
        '{"destination": "vypis-neuc-data", "primary_key": ["STATS_PK", "DATUM_START", "DATUM_END", "UROK_SAZ'
        'BA", "DATUM_ZMENY"], "columns": ["UROK_SAZBA", "DATUM_ZMENY", "STATS_PK", "DATUM_START", "DATUM_END"'
        '], "incremental": true}'),
    'vypis-neuc-data/upd_VYPIS2020_01.TXT-data.csv': (
        '"0,10",01.01.2020,175a0bd3fd7e901f6dc4542be29e2c81,01.01.2020,31.01.2020\n'),
    'vypis-stats.manifest': (
        '{"destination": "vypis-stats", "primary_key": ["PK"], "columns": ["CISLO_UCTU", "MENA", "NAZEV_UCTU"'
        ', "CISLO_VYPISU", "ROK_VYPISU", "DATUM_START", "ZUSTATEK_START", "DATUM_END", "ZUSTATEK_END", "OBRAT'
        '_DR", "OBRAT_CR", "UROK_SAZBA_START", "UROK_SAZBA_END", "FREKVENCE", "PK"], "incremental": true}'),
    'vypis-stats/upd_VYPIS2020_01.TXT-stats.csv': (
        '123456789/0300,CZK,Test account,12,2020,01.01.2020,"1000,00",31.01.2020,"1500,50","-100,00","600,50"'
        ',"0,10","0,10",M,175a0bd3fd7e901f6dc4542be29e2c81\n'),
}

if __name__ == '__main__':
    unittest.main()
