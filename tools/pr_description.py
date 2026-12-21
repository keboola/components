"""The `After release` section of a pull request description (ADR-0010).

A PR that changes a component says in its description what happens in production once the change is released.
This module answers one mechanical question: is that section there, and does it say anything? Whether the
statement is true is the reviewer's job.

The contract, in the order the code applies it:

1. The section starts at a Markdown heading (`#` to `######`, or a line underlined with `===` or `---`) whose
   whole text is `After release`, in any letter case; emphasis marks, punctuation and emoji are ignored.
   Headings inside code blocks, HTML comments, collapsed <details> blocks, quotes or list items do not count:
   a reader does not see them as a section of the description.
2. The section ends at the next heading of the same or a higher level, at a horizontal rule, or at the end.
3. It says something when it holds at least `MIN_WORDS` words that are not headings, HTML comments, HTML tags,
   links, collapsed, struck-through or quoted text. A placeholder (`N/A`, `None`) is not a statement, and a
   section that still holds `TODO`, `TBD` or `FIXME` is not finished.

It never passes a description without the heading. When it fails, the message names the line that looks like
an attempt, so the author can fix it by editing the description.
"""

import html
import re
import unicodedata

TITLE = "after release"
MIN_WORDS = 3

_ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_UNDERLINE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_URL = re.compile(r"(?:https?://|www\.)\S+")
# a Markdown link or image, inline or by reference: its label or alt text is not a statement
_MD_LINK = re.compile(r"!?(?<!\\)\[[^\]]*\]\([^)]*\)|!?(?<!\\)\[[^\]]*\]\[[^\]]*\]")
_TAG = re.compile(r"</?[A-Za-z][^>]*>")
_WORD = re.compile(r"[^\W_]+")
_CODE_SPAN = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)")
_HIDDEN = re.compile(r"<!--|<details\b[^>]*>", re.IGNORECASE)
_DETAILS = re.compile(r"<(/)?details\b[^>]*>", re.IGNORECASE)
_STRUCK = re.compile(r"~~.*?~~|<(del|s|strike)\b[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL)
_UNFINISHED = re.compile(r"\b(?:TODO|FIXME|[Tt][Bb][Dd])\b")
_QUOTE = re.compile(r"^ {0,3}>")
_NEAR = re.compile(r"after[\s\-_]*(?:the[\s\-_]+)?release|post[\s\-_]*release")


def _clean(line):
    """A line without invisible format characters (zero-width space, BOM)."""
    return "".join(ch for ch in line if unicodedata.category(ch) != "Cf")


def _title(text):
    """Heading text reduced to what is compared: letters and digits only, one space between words, lower case.

    So emphasis marks, a closing colon and an emoji around the words do not matter; any other word does.
    """
    return " ".join(_WORD.findall(html.unescape(_STRUCK.sub(" ", text)))).casefold()


def _visible(line, state, collapsed_counts):
    """The part of a line a reader sees; `state` carries an open HTML comment or <details> block across lines."""
    kept = []
    rest = line
    while rest:
        if state["comment"]:
            end = rest.find("-->")
            if end < 0:
                break
            state["comment"] = False
            rest = rest[end + 3:]
            continue
        if state["details"]:
            mark = _DETAILS.search(rest)
            if not mark:
                break
            state["details"] += -1 if mark.group(1) else 1
            rest = rest[mark.end():]
            continue
        opening = _HIDDEN.search(rest) if not collapsed_counts else re.search(r"<!--", rest)
        if not opening:
            kept.append(rest)
            break
        kept.append(rest[:opening.start()])
        if opening.group(0) == "<!--":
            state["comment"] = True
        else:
            state["details"] = 1
        rest = rest[opening.end():]
    return "".join(kept)


def _lines(body, collapsed_counts=False):
    """Yield (number, kind, text) per line; kind is 'text', 'code' or 'blank'.

    Text a reader does not see is removed: HTML comments, and collapsed <details> blocks unless
    `collapsed_counts` is set (used only to tell the author where a hidden section is).
    """
    fence = None
    state = {"comment": False, "details": 0}
    for number, raw in enumerate((body or "").splitlines(), 1):
        line = _clean(raw)
        if fence:
            closing = _FENCE.match(line)
            if closing and closing.group(1)[0] == fence[0] and len(closing.group(1)) >= len(fence) \
                    and not closing.group(2).strip():
                fence = None
            elif not state["details"]:
                yield number, "code", line
            continue
        # `<details>` or `<!--` written as inline code is text about HTML, not HTML
        line = _visible(_CODE_SPAN.sub(lambda span: span.group(0).replace("<", "\u2039"), line), state,
                        collapsed_counts)
        opening = _FENCE.match(line)
        if opening and not (opening.group(1)[0] == "`" and "`" in opening.group(2)):
            fence = opening.group(1)
            continue
        if line.strip():
            yield number, "text", line
        else:
            yield number, "blank", ""


def _words(text):
    """The words of a statement: no links, HTML tags or struck-through text."""
    text = _STRUCK.sub(" ", text)
    # brackets in inline code are code (`state["tables"]["orders"]`), not a link
    text = _CODE_SPAN.sub(lambda span: re.sub(r"[\[\]]", " ", span.group(0)), text)
    text = _TAG.sub(" ", _URL.sub(" ", _MD_LINK.sub(" ", text)))
    return _WORD.findall(html.unescape(text))


def find_sections(body, collapsed_counts=False):
    """Every `After release` section as (line number, level, [content lines])."""
    lines = list(_lines(body, collapsed_counts))
    sections = []
    current = None
    for index, (number, kind, text) in enumerate(lines):
        heading = None
        if kind == "text":
            atx = _ATX.match(text)
            if atx:
                heading = (len(atx.group(1)), atx.group(2) or "")
            elif _UNDERLINE.match(text) and index and lines[index - 1][1] == "text" \
                    and _title(lines[index - 1][2]) == TITLE \
                    and (index < 2 or lines[index - 2][1] != "text"):
                # `After release` underlined with === or ---: the line above was the heading.
                if current and current[2] and current[2][-1] is lines[index - 1][2]:
                    current[2].pop()
                level = 1 if text.strip().startswith("=") else 2
                current = [lines[index - 1][0], level, []]
                sections.append(current)
                continue
        if heading:
            level, title = heading
            if _title(title) == TITLE:
                current = [number, level, []]
                sections.append(current)
            elif current and level <= current[1]:
                current = None
            continue
        if current is None:
            continue
        if kind == "text" and _RULE.match(text):
            current = None
        elif kind == "code" or not _QUOTE.match(text):
            current[2].append(text)
    return [(number, level, content) for number, level, content in sections]


def near_misses(body):
    """Lines that look like an attempt at the section but are not its heading."""
    found = []
    for number, kind, text in _lines(body, collapsed_counts=True):
        if kind != "text":
            continue
        atx = _ATX.match(text)
        if atx and _title(atx.group(2) or "") == TITLE:
            continue
        probe = _title(text)
        if not _NEAR.search(probe):
            continue
        looks_like_title = bool(atx) or len(_words(probe)) <= 6 or re.match(r"^\W*(?:after|post)", probe)
        if looks_like_title:
            found.append((number, text.strip()))
    return found


def check(body):
    """Return (ok, message). ok is True only when an `After release` section with a statement exists."""
    sections = find_sections(body)
    best = 0
    unfinished = None
    for number, _level, content in sections:
        statement = "\n".join(content)
        count = len(_words(statement))
        marker = _UNFINISHED.search(_STRUCK.sub(" ", statement))
        if marker:
            unfinished = (number, marker.group(0))
        elif count >= MIN_WORDS:
            return True, f"`After release` section found at line {number} ({count} words)."
        best = max(best, count)
    if unfinished:
        return False, (f"The `After release` section at line {unfinished[0]} is not finished: it holds "
                       f"`{unfinished[1]}`. Write the statement before the merge.")
    if sections:
        number = sections[0][0]
        if best == 0:
            return False, (f"The `After release` section at line {number} is empty. Write under the heading what "
                           "changes in production once this is released, what can go wrong, what was verified "
                           "and whether a rollback works.")
        return False, (f"The `After release` section at line {number} holds no statement ({best} "
                       f"word{'s' if best != 1 else ''}). A placeholder is not enough: say what changes in "
                       "production once this is released, and why. \"No effect\" needs its reason.")
    message = ("The description has no `After release` section. Add a heading `## After release` on its own "
               "line and under it what changes in production once this is released (ADR-0010).")
    collapsed = find_sections(body, collapsed_counts=True)
    if collapsed:
        return False, (f"The `After release` section at line {collapsed[0][0]} is inside a collapsed <details> "
                       "block. Move it out: what a change does in production must be visible without a click.")
    misses = near_misses(body)
    if misses:
        shown = "; ".join(f"line {number}: \"{text[:80]}\"" for number, text in misses[:3])
        message += (" These lines look like an attempt but are not that heading (it must be a Markdown heading "
                    f"with exactly the text `After release`, the statement under it): {shown}.")
    return False, message


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    else:
        text = sys.stdin.read()
    ok, message = check(text)
    print(("ok: " if ok else "fail: ") + message)
    sys.exit(0 if ok else 1)
