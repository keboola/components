# -*- coding: utf-8 -*-
"""Control port of the keboola.vcr recording proxy, for the Python 2 tests (docs/testing.md, "the recording proxy").

As a script it runs one command inside one cassette:
    python tests/vcr_control.py <absolute cassette path> <command> [args...]
Without VCR_CONTROL_URL the command runs live, without the proxy.
"""
import json
import os
import subprocess
import sys
import urllib2

CONTROL_URL = os.environ.get('VCR_CONTROL_URL', '')
MODE = (os.environ.get('VCR_MODE') or 'replay') if CONTROL_URL else 'live'

# The control port is called directly, never through HTTPS_PROXY/HTTP_PROXY.
_opener = urllib2.build_opener(urllib2.ProxyHandler({}))


def _call(path, payload):
    request = urllib2.Request(CONTROL_URL.rstrip('/') + path, json.dumps(payload),
                              {'Content-Type': 'application/json'})
    try:
        response = _opener.open(request, timeout=30)
    except urllib2.HTTPError as e:
        response = e
    return json.loads(response.read())


def start(cassette):
    answer = _call('/start', {'cassette': cassette})
    if 'error' in answer:
        raise RuntimeError('VCR proxy /start failed: %s' % answer['error'])


def stop():
    """Ends the cassette. Returns a list of problems: recording errors and replayed requests with no answer."""
    answer = _call('/stop', {})
    problems = list(answer.get('errors') or [])
    if answer.get('error'):
        problems.append(answer['error'])
    unmatched = answer.get('unmatched') or []
    if unmatched:
        problems.append('%d request(s) had no recorded answer in %s: %s. Record again (VCR_MODE=record) or adjust '
                        'tests/vcr.json.' % (len(unmatched), answer.get('cassette'), '; '.join(unmatched)))
    return problems


def main(argv):
    cassette, command = argv[1], argv[2:]
    if not CONTROL_URL:
        return subprocess.call(command)
    start(cassette)
    try:
        code = subprocess.call(command)
    finally:
        problems = stop()
    for problem in problems:
        sys.stderr.write('VCR proxy: %s\n' % problem)
    return 1 if problems else code


if __name__ == '__main__':
    sys.exit(main(sys.argv))
