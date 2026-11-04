"""Test-only entry point for the VCR functional tests.

The component starts from `main.py` and its image has no VCR libraries, so the sanitizers live here and not in the
component. The scaffolder and the test runner both use this file as the component script: they read
`VCR_SANITIZERS` from it, then run it as `__main__`, which runs `main.py` unchanged.
"""

import logging
import os
import runpy
import sys
from pathlib import Path

import keboola.vcr.recorder
from keboola.vcr import DefaultSanitizer, TokenSanitizer

COMPONENT_DIR = Path(__file__).resolve().parent.parent

# BigQuery load jobs upload the CSV with a resumable upload: the client needs the `Location` header of the first
# response (and `Range` of an unfinished chunk) to continue. keboola.vcr always adds a DefaultSanitizer that keeps
# only content-type, content-length and accept, which would drop them from the cassette and break replay.
_UPLOAD_HEADERS = {"location", "range"}


def _keep_upload_headers(create_default_sanitizer):
    def create(secrets):
        sanitizer = create_default_sanitizer(secrets)
        sanitizer.safe_headers.update(_UPLOAD_HEADERS)
        return sanitizer

    create.keeps_upload_headers = True
    return create


# The scaffolder and the runner load this file once per case: wrap the factory only once.
if not getattr(keboola.vcr.recorder.create_default_sanitizer, "keeps_upload_headers", False):
    keboola.vcr.recorder.create_default_sanitizer = _keep_upload_headers(
        keboola.vcr.recorder.create_default_sanitizer
    )


# google-cloud-bigquery logs "OpenTelemetry ... could not be imported" at DEBUG once per process, so only the first
# case of a run would record it and replay would depend on test order. The recorder captures DEBUG; this logger stays
# at INFO in the tests.
logging.getLogger("google.cloud.bigquery.opentelemetry_tracing").setLevel(logging.INFO)


def _values_to_redact() -> list[str]:
    """Values tests/setup/record.sh asks to redact (the service account e-mail); empty during replay."""
    path = os.environ.get("VCR_REDACT_VALUES_FILE")
    if not path:
        return []
    return [line.strip() for line in Path(path).read_text().splitlines() if line.strip()]


VCR_SANITIZERS = [
    # `assertion` is the signed service-account JWT sent to the token endpoint.
    DefaultSanitizer(additional_sensitive_fields=["assertion"], additional_safe_headers=sorted(_UPLOAD_HEADERS)),
    TokenSanitizer(tokens=_values_to_redact()),
]

if __name__ == "__main__":
    sys.path.insert(0, str(COMPONENT_DIR))
    runpy.run_path(str(COMPONENT_DIR / "main.py"), run_name="__main__")
