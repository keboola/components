"""Makes the VCR tooling work with the old keboola.component (1.4.2) this component is pinned to.

Import it before a recording or a replay starts. It changes nothing in the component itself.
"""

import logging

from keboola.component.base import ComponentBase
from keboola.component.interface import CommonInterface
from keboola.vcr.log_capture import LogCaptureHandler

# The recorder asks the component whether it replays; the old library has no such hook.
if not hasattr(ComponentBase, "_should_vcr_replay"):
    ComponentBase._should_vcr_replay = lambda self: False

# The old library removes root log handlers while it iterates over them, so every second one survives. Whether
# the recorder's log capture survives then depends on how many handlers earlier test cases left behind, and the
# recorded logs stop matching the replayed ones. Put the capture handler back after the component set up logging.
_set_default_logger = CommonInterface.set_default_logger


def _set_default_logger_keeping_capture(*args, **kwargs):
    root = logging.getLogger()
    capture_handlers = [h for h in root.handlers if isinstance(h, LogCaptureHandler)]
    result = _set_default_logger(*args, **kwargs)
    for handler in capture_handlers:
        if handler not in root.handlers:
            root.addHandler(handler)
    return result


CommonInterface.set_default_logger = staticmethod(_set_default_logger_keeping_capture)
