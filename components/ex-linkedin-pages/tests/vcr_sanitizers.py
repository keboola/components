"""What must not reach a recorded cassette or an expected table of the functional tests (tests/functional).

Used only by the test tooling (through tests/vcr_entry.py); a normal run of the component never loads it.

Every real identifier is replaced by a made-up one before the component reads a response, so the component, its
output tables, its logs and the cassette know only made-up identifiers:
- people (likes, comments, the authorizing admin) and media become numbered placeholders,
- numeric ids (posts, activities, comments, organizations) become numbers that start with 99999,
- ids listed in the environment variable VCR_REAL_IDS (the test organization) become the made-up id given there,
  which must start with 99999 too,
- the version tag of an organization becomes 99999,
- the name and the vanity name of an organization become "Test Organization N" and "test-organization-N",
- the text of posts and comments and the title and alternative text of media are redacted.
The same real identifier always gets the same made-up one. While recording, tests/record.py translates the made-up
ids in outgoing requests back to the real ones (real_ids), because the component sends post and organization ids
back to the API.
"""

import json
import os
import re

from keboola.vcr import BodyFieldSanitizer, CallbackSanitizer, DefaultSanitizer

FAKE_ID_PREFIX = "99999"

# VCR_REAL_IDS='{"<made-up id>": "<real id>"}', set only while recording.
_fake_to_real: dict[str, str] = dict(json.loads(os.environ.get("VCR_REAL_IDS") or "{}"))
_real_to_fake: dict[str, str] = {real: fake for fake, real in _fake_to_real.items()}
_placeholders: dict[str, str] = {}
_fake_names: dict[str, str] = {}

# A placeholder or a made-up id must never be replaced again: the recorder may pass one response through twice.
_NAMED_URN = re.compile(r"urn:li:(person|member|image|video|document|digitalmediaAsset):(?!id\d+\b)[A-Za-z0-9_-]+")
# Not after a dot: the fractional part of a number (an engagement rate) is not an id.
_LONG_ID = re.compile(rf"(?<![\d.])(?!{FAKE_ID_PREFIX})\d{{15,}}(?!\d)")
_ORGANIZATION_ID = re.compile(
    rf"(urn(?::|%3A)li(?::|%3A)(?:organization|company|organizationBrand)(?::|%3A))(?!{FAKE_ID_PREFIX})(\d+)(?!\d)"
)
_FAKE_ID = re.compile(r"(?<!\d)\d+(?!\d)")
_ORGANIZATION_NAME = re.compile(r'"(vanityName|localizedName)"\s*:\s*"((?:[^"\\]|\\.)+)"')
# The version tag of an organization record: not an id, but a real value of the test page. Always the same made-up one.
_VERSION_TAG = re.compile(r'("versionTag"\s*:\s*"?)\d+')
_FAKE_NAMES = {"vanityName": "test-organization-", "localizedName": "Test Organization "}


def _replace_named(match: re.Match) -> str:
    placeholder = _placeholders.setdefault(match.group(0), f"id{len(_placeholders) + 1}")
    return f"urn:li:{match.group(1)}:{placeholder}"


def _fake_id(real: str) -> str:
    if real not in _real_to_fake:
        fake = FAKE_ID_PREFIX + str(len(_real_to_fake) + 1).zfill(max(len(real) - len(FAKE_ID_PREFIX), 4))
        _real_to_fake[real] = fake
        _fake_to_real[fake] = real
    return _real_to_fake[real]


def _replace_long_id(match: re.Match) -> str:
    return _fake_id(match.group(0))


def _replace_organization_id(match: re.Match) -> str:
    return match.group(1) + _fake_id(match.group(2))


def _register_organization_name(match: re.Match) -> None:
    prefix, real = _FAKE_NAMES[match.group(1)], match.group(2)
    if not real.startswith(prefix) and real not in _fake_names:
        _fake_names[real] = prefix + str(sum(fake.startswith(prefix) for fake in _fake_names.values()) + 1)


def fake_ids(text: str) -> str:
    """Replaces every real identifier in the text by its made-up one."""
    for match in _ORGANIZATION_NAME.finditer(text):
        _register_organization_name(match)
    # A name is replaced only where it is a whole JSON string value, never inside a key, a number or another text.
    for real, fake in _fake_names.items():
        text = re.sub(rf'"{re.escape(real)}"(?!\s*:)', lambda _match, fake=fake: f'"{fake}"', text)
    for real, fake in list(_real_to_fake.items()):
        text = re.sub(rf"(?<![\d.]){re.escape(real)}(?!\d)", fake, text)
    text = _VERSION_TAG.sub(lambda match: match.group(1) + FAKE_ID_PREFIX, text)
    text = _NAMED_URN.sub(_replace_named, text)
    text = _ORGANIZATION_ID.sub(_replace_organization_id, text)
    return _LONG_ID.sub(_replace_long_id, text)


def real_ids(text: str) -> str:
    """Replaces every made-up id in the text by the real one it stands for (outgoing requests while recording)."""
    return _FAKE_ID.sub(lambda match: _fake_to_real.get(match.group(0), match.group(0)), text)


def _fake_ids_in_response(response: dict) -> dict:
    body = response.get("body")
    if isinstance(body, dict) and body.get("string"):
        raw = body["string"]
        if isinstance(raw, bytes):
            body["string"] = fake_ids(raw.decode("utf-8")).encode("utf-8")
        else:
            body["string"] = fake_ids(raw)
    return response


def _fake_ids_in_request(request):
    request.uri = fake_ids(request.uri)
    return request


VCR_SANITIZERS = [
    DefaultSanitizer(),
    CallbackSanitizer(before_request=_fake_ids_in_request, before_response=_fake_ids_in_response,
                      scrub_before_read=True),
    BodyFieldSanitizer(fields=["text", "commentary", "altText", "title"], scrub_before_read=True),
]
