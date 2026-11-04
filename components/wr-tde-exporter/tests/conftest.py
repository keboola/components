# -*- coding: utf-8 -*-
"""Recording proxy markers for the Python tests. Without VCR_CONTROL_URL every test runs live, as before.

@pytest.mark.vcr                     the test's HTTP traffic is recorded in, and replayed from, its own cassette
                                     tests/cassettes/<module>/<test>.json
@pytest.mark.vcr_live_only(reason)   the test runs live (record mode lets it through unrecorded); skipped in replay
"""
import os
import re

import pytest

import vcr_control

CASSETTE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cassettes')


def pytest_configure(config):
    config.addinivalue_line('markers', 'vcr: record and replay the test in its own cassette')
    config.addinivalue_line('markers', 'vcr_live_only(reason): runs live, skipped in VCR replay')


@pytest.fixture(autouse=True)
def _vcr_cassette(request):
    if not vcr_control.CONTROL_URL:
        yield
        return
    live_only = request.node.get_closest_marker('vcr_live_only')
    if live_only is not None:
        if vcr_control.MODE == 'replay':
            pytest.skip('Live-only test, skipped in VCR replay: %s' % live_only.args[0])
        yield
        return
    if request.node.get_closest_marker('vcr') is None:
        yield
        return
    name = re.sub(r'[^A-Za-z0-9@._-]+', '_', request.node.name).strip('_')
    vcr_control.start(os.path.join(CASSETTE_DIR, request.module.__name__.split('.')[-1], name + '.json'))
    try:
        yield
    finally:
        problems = vcr_control.stop()
    if problems:
        pytest.fail('VCR proxy: ' + ' | '.join(problems))
