"""Tests of tools/pr_description.py: the `After release` section of a PR description (ADR-0010).

Run: uvx pytest tools/tests/test_pr_description.py
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pr_description import check

STATEMENT = "The image is rebuilt with the same libraries. Expected: no change for existing configurations."

PASS = {
    "plain": f"Fixes the build.\n\n## After release\n\n{STATEMENT}\n",
    "crlf line ends": f"Fixes the build.\r\n\r\n## After release\r\n\r\n{STATEMENT}\r\n",
    "other level": f"### After release\n{STATEMENT}",
    "letter case": f"## AFTER RELEASE\n{STATEMENT}",
    "closing colon": f"## After release:\n{STATEMENT}",
    "emphasis in the heading": f"## **After release**\n{STATEMENT}",
    "emoji in the heading": f"## \U0001f680 After release\n{STATEMENT}",
    "closing hashes": f"## After release ##\n{STATEMENT}",
    "underlined heading": f"Summary here.\n\nAfter release\n-------------\n{STATEMENT}",
    "double underlined heading": f"After release\n===\n{STATEMENT}",
    "non-breaking space": f"## After release\n{STATEMENT}",
    "sub-headings inside": f"## After release\n### What changes\n{STATEMENT}\n### Rollback\nWorks.\n## Testing\nran",
    "list as the statement": "## After release\n- image is rebuilt\n- no change for configurations\n",
    "code block as the statement": "## After release\n```\nlibraries pinned to live versions\n```\n",
    "first in the description": f"## After release\n{STATEMENT}\n\n## Summary\nfoo",
    "empty one, then a filled one": f"## After release\n\n## Summary\nfoo\n\n## After release\n{STATEMENT}",
    "comment and statement": f"## After release\n<!-- say what happens -->\n{STATEMENT}",
    "entity in the heading": f"## After&nbsp;release\n{STATEMENT}",
    "details inside the section": f"## After release\n{STATEMENT}\n<details><summary>log</summary>\n\nx\n</details>",
    "after a details block": f"<details>\n<summary>log</summary>\n\n## Notes\nx\n</details>\n\n## After release\n{STATEMENT}",
    "quote and own words": f"## After release\n> What changes once this is released?\n\n{STATEMENT}",
    "details named in inline code": f"The check skips `<details>` blocks and `<!--` comments.\n\n## After release\n{STATEMENT}",
    "comment marker in double backticks": f"Use ``<!-- note -->`` here.\n\n## After release\n{STATEMENT}",
    "sentence with a link inside": "## After release\nRollback works, see [the runbook](https://example.com/r) first.",
    "indexes in inline code": '## After release\nPreserves `state["tables"]["orders"]`.\n',
    "escaped bracket before a link": "## After release\nRejects \\[ in `state[\"tables\"]` keys; see "
                                     "[migration notes](https://example.com/notes).\n",
    "todo as part of a name": "## After release\nThe table todoist_items keeps its columns and its primary key.",
}

FAIL = {
    "empty description": "",
    "no description": None,
    "no section": "Fixes the build.\n\nNothing changes for users: no release.\n",
    "heading only, at the end": "Fixes the build.\n\n## After release\n",
    "heading only, next section follows": "## After release\n\n## Testing\nran the tests and they pass\n",
    "only a comment": "## After release\n<!-- what changes in production once this is released -->\n\n## Notes\nx y z",
    "multi-line comment": "## After release\n<!--\nwhat changes in production\nonce this is released\n-->\n",
    "placeholder": "## After release\nTBD\n",
    "not applicable": "## After release\nN/A\n",
    "dash": "## After release\n-\n",
    "only sub-headings": "## After release\n### What changes\n### Rollback\n",
    "heading in a code block": f"Template:\n```markdown\n## After release\n{STATEMENT}\n```\n",
    "heading in a tilde block": f"~~~\n## After release\n{STATEMENT}\n~~~\n",
    "heading in an unclosed code block": f"```\n## After release\n{STATEMENT}\n",
    "heading in a comment": f"<!--\n## After release\n{STATEMENT}\n-->\nFixes the build.",
    "quoted heading": f"> ## After release\n> {STATEMENT}\n",
    "heading in a list": f"- ## After release\n  {STATEMENT}\n",
    "indented as code": f"Text.\n\n    ## After release\n    {STATEMENT}\n",
    "no space after hashes": f"##After release\n{STATEMENT}",
    "bold line, not a heading": f"**After release**\n{STATEMENT}",
    "label in a sentence": f"After release: {STATEMENT}",
    "numbered heading": f"## 3. After release\n{STATEMENT}",
    "longer heading": f"## After release notes\n{STATEMENT}",
    "statement on the heading line": "## After release: nothing changes, tests only\n",
    "other wording": f"## Post-release impact\n{STATEMENT}",
    "footer link after an empty section": "## After release\n\nhttps://claude.ai/code/session_0123456789abcdef\n",
    "link with a label after an empty section": "## After release\n\n[Link to the agent session](https://example.com/s/1)\n",
    "link with code as its label": "## After release\n\n[`the session`](https://example.com/s/1)\n",
    "link with indexed code as its label": '## After release\n\n[`state["tables"]["orders"]`](https://example.com/s)\n',
    "only an image": "## After release\n\n![screenshot of the job log](https://example.com/a.png)\n",
    "only a reference link": "## After release\n\n[see the ticket for details][1]\n\n[1]: https://example.com/t\n",
    "rule and footer after an empty section": "## After release\n\n---\nOpened by the bot for the support team.\n",
    "inside details": f"<details>\n<summary>more</summary>\n\n## After release\n{STATEMENT}\n\n</details>",
    "details titled like the section": f"<details>\n<summary>After release</summary>\n\n{STATEMENT}\n</details>",
    "statement only in details": f"## After release\n<details><summary>more</summary>\n\n{STATEMENT}\n</details>",
    "upstream notes in details": f"Bumps x.\n<details>\n<summary>Release notes</summary>\n\n## After release\n\n"
                                 f"{STATEMENT}\n\n</details>\n\nThe bot rebases this PR.",
    "struck through": f"## ~~After release~~\n\n~~{STATEMENT}~~\n\nEdited after review.",
    "statement struck through": f"## After release\n\n~~{STATEMENT}~~\n",
    "statement deleted with a tag": f"## After release\n\n<del>{STATEMENT}</del>\n",
    "only a quoted question": "## After release\n\n> What changes for existing configurations once this is released?\n",
    "todo": "## After release\n\nTODO: fill in after the release is tested.\n",
    "tbd in a sentence": "## After release\n\nThe image is rebuilt. Rollback: tbd, ask the platform team.\n",
    "real details after inline code": f"About `x`.\n<details>\n\n## After release\n{STATEMENT}\n</details>",
    "mentioned in prose": "This PR has no After release section because it only changes the tests of the folder.",
}


@pytest.mark.parametrize("name", PASS)
def test_passes(name):
    ok, message = check(PASS[name])
    assert ok, message


@pytest.mark.parametrize("name", FAIL)
def test_fails(name):
    ok, message = check(FAIL[name])
    assert not ok, message


def test_message_names_the_line_that_looks_like_an_attempt():
    ok, message = check(f"Summary.\n\n**After release:** {STATEMENT}")
    assert not ok
    assert "line 3" in message and "## After release" in message


def test_message_names_a_collapsed_section():
    ok, message = check(f"<details>\n<summary>more</summary>\n\n## After release\n{STATEMENT}\n\n</details>")
    assert not ok and "collapsed" in message and "line 4" in message


def test_message_names_an_unfinished_section():
    ok, message = check("## After release\n\nTODO: fill in after the release is tested.\n")
    assert not ok and "not finished" in message and "TODO" in message


def test_message_tells_empty_from_placeholder():
    assert "is empty" in check("## After release\n")[1]
    assert "no statement" in check("## After release\nN/A\n")[1]
