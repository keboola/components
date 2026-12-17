"""Tests of the `email` category of tools/cassette_check.py. Run: uvx pytest tools/tests"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cassette_check as cc  # noqa: E402


def emails(text):
    return [offset for offset, category in cc.scan_text(text) if category == "email"]


@pytest.mark.parametrize(
    "text",
    [
        '"ssh_url": "git@github.com:octo-org/repo.git"',
        '"clone": "git@github.com:octo-org/repo.git", "ssh": "git@github.com:octo-org/other.git"',
        '"email": "alice@example.com"',
        '"email": "bob@mail.test"',
    ],
)
def test_not_flagged(text):
    assert not emails(text)


@pytest.mark.parametrize(
    "text",
    [
        '"email": "jane.doe@company.cz"',
        "mail me at jane@company.cz: any time",
        '"email": "jane@github.com"',
        '"ssh_url": "agit@github.com:octo-org/repo.git"',
        '"ssh_url": "git@github.com.attacker.io:octo-org/repo.git"',
        '"ssh_url": "git@gitlab.com:octo-org/repo.git"',
    ],
)
def test_flagged(text):
    assert emails(text)


def test_real_address_next_to_ssh_remote_is_flagged():
    text = '"ssh_url": "git@github.com:octo-org/repo.git", "email": "jane@company.cz"'
    assert emails(text) == [text.index("jane@")]
