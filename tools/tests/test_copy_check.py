"""Tests of the component copy check (tools/copy_check.py, ADR-0007). Run: uvx pytest tools/tests"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import copy_check as cc

TABLE = """| Feature | Supported | Notes |
|---|---|---|
| Incremental fetch | Yes | From a date. |
| Incremental load | Yes | By primary key. |
| Deleted records | Partly | Archived objects only. |
| Custom data | Yes | Custom objects. |
| Authentication | — | API token. |
| Network | — | No setup needed. |
| Typed tables | No | |
| Development branches | Yes | Reads only. |"""

PREREQ = """## Prerequisites

- Account and plan: An account.
- **Access:** A token.
- Permissions: Read.
- Network: No network setup needed.
- Set up first: Nothing.
"""


def make(tmp_path, long_text, readme):
    folder = tmp_path / "components" / "ex-test"
    (folder / "component_config").mkdir(parents=True)
    (folder / cc.LONG).write_text(long_text, encoding="utf-8")
    (folder / "README.md").write_text(readme, encoding="utf-8")
    return folder


def test_not_adopted_never_fails(tmp_path):
    folder = make(tmp_path, "Just prose.\n", "# Test\n")
    assert cc.check_folder(folder) == ("not adopted", [])


def test_valid_layout_passes(tmp_path):
    folder = make(tmp_path, f"Intro.\n\n{TABLE}\n\nMore.\n", f"# Test\n\n## Features\n\n{TABLE}\n\n{PREREQ}\n## Setup\n")
    assert cc.check_folder(folder) == ("ok", [])


def test_crlf_readme_passes(tmp_path):
    readme = f"# Test\n\n## Features\n\n{TABLE}\n\n{PREREQ}".replace("\n", "\r\n")
    folder = make(tmp_path, f"{TABLE}\n", readme)
    assert cc.check_folder(folder)[0] == "ok"


def test_missing_row_fails(tmp_path):
    table = "\n".join(line for line in TABLE.split("\n") if "Custom data" not in line)
    folder = make(tmp_path, table, f"## Features\n\n{table}\n\n{PREREQ}")
    state, problems = cc.check_folder(folder)
    assert state == "failed" and any("rows must be exactly" in p for p in problems)


def test_bad_value_and_draft_marks_fail(tmp_path):
    table = TABLE.replace("| Typed tables | No |", "| Typed tables | Maybe |").replace("| Custom data | Yes |", "| Custom data | ? |")
    folder = make(tmp_path, table, f"## Features\n\n{table}\n\n{PREREQ}")
    problems = cc.check_folder(folder)[1]
    assert any("Typed tables: Supported must be one of" in p for p in problems)
    assert any("Custom data: still a draft" in p for p in problems)


def test_text_rows_need_dash_and_note(tmp_path):
    table = TABLE.replace("| Authentication | — | API token. |", "| Authentication | Yes | |")
    folder = make(tmp_path, table, f"## Features\n\n{table}\n\n{PREREQ}")
    problems = cc.check_folder(folder)[1]
    assert any("Authentication: Supported is '—'" in p for p in problems)
    assert any("Authentication: needs a note" in p for p in problems)


def test_readme_table_must_match(tmp_path):
    other = TABLE.replace("By primary key.", "Appends rows.")
    folder = make(tmp_path, TABLE, f"## Features\n\n{other}\n\n{PREREQ}")
    assert "README: the Features table differs from the one in the long description" in cc.check_folder(folder)[1]


def test_hints_of_a_draft_fail_in_notes(tmp_path):
    for hint in ("? (secret field `#token`)", "? (Developer Portal `dataTypeSupport`)"):
        rows = cc.parse_table(TABLE.replace("API token.", hint))
        assert any("Authentication: still a draft" in p for p in cc.check_table(rows, "x"))


def test_header_spacing_is_still_adopted(tmp_path):
    table = TABLE.replace("| Feature | Supported | Notes |", "|Feature   | Supported |  Notes|")
    folder = make(tmp_path, table, f"## Features\n\n{TABLE}\n\n{PREREQ}")
    assert cc.check_folder(folder) == ("ok", [])


def test_table_without_separator_fails(tmp_path):
    for broken in ("", "|---|---|"):
        table = TABLE.replace("|---|---|---|", broken)
        folder = make(tmp_path / str(len(broken)), table, f"## Features\n\n{table}\n\n{PREREQ}")
        assert any("line under the header" in p for p in cc.check_folder(folder)[1])


def test_pipes_in_cells(tmp_path):
    left, right = TABLE.replace("API token.", r"A \| B"), TABLE.replace("API token.", r"A \| C")
    folder = make(tmp_path, left, f"## Features\n\n{right}\n\n{PREREQ}")
    assert "README: the Features table differs from the one in the long description" in cc.check_folder(folder)[1]
    rows = cc.parse_table(TABLE.replace("API token.", "A | B"))
    assert any("more than three cells" in p for p in cc.check_table(rows, "x"))


def test_missing_last_cell_is_an_empty_note(tmp_path):
    short = TABLE.replace("| Typed tables | No | |", "| Typed tables | No |")
    assert short != TABLE
    folder = make(tmp_path, TABLE, f"## Features\n\n{short}\n\n{PREREQ}")
    assert cc.check_folder(folder) == ("ok", [])
    rows = cc.parse_table(TABLE.replace("| Authentication | — | API token. |", "| Authentication | — |"))
    assert any("Authentication: needs a note" in p for p in cc.check_table(rows, "x"))


def test_prerequisites_order(tmp_path):
    prereq = PREREQ.replace("- Permissions: Read.\n", "").replace("- Set up first: Nothing.\n", "- Set up first: Nothing.\n- Permissions: Read.\n")
    folder = make(tmp_path, TABLE, f"## Features\n\n{TABLE}\n\n{prereq}")
    assert any("Prerequisites items must be" in p for p in cc.check_folder(folder)[1])


def test_draft_fills_what_the_repo_settles(tmp_path):
    folder = tmp_path / "components" / "ex-db"
    (folder / "component_config").mkdir(parents=True)
    (folder / "component_config" / "configSchema.json").write_text(
        '{"properties": {"#password": {}, "ssh": {}, "incremental": {}}}', encoding="utf-8")
    text = cc.draft(folder)
    rows = cc.parse_table(text)
    assert [r[0] for r in rows] == list(cc.ROWS)
    assert {r[0]: r[2] for r in rows}["Network"] == "SSH tunnel available."
    assert "#password" in {r[0]: r[2] for r in rows}["Authentication"]
    # a draft is not mergeable
    assert any("still a draft" in p for p in cc.check_table(rows, "draft"))
