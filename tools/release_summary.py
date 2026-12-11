"""The release summary of a release PR (ADR-0010, rule 3): the text side.

A release PR raises a version, so it ships everything merged into the folder since the app's last release. Its
description says so item by item, under a heading `Release summary`:

    ## Release summary

    ### <vendor>.<app> 1.2.0

    - **#583**: Verified: the job of the test configuration ran on the test image.
    - **Rebuild**: Not verified: the base image is not pinned. Would show as a failed start of the job.
    - **Portal properties**: None differ from the live ones.
    - **Tests**: Run by ci-ok on this PR.
    - **Platform run**: Not run, because the folder has no test configuration.
    - **Way back**: Set the tag back to 1.1.9; the component keeps no state.

`tools/release summary` prints this skeleton with the facts for the author as quoted lines (`>`) under each item.
`check()` answers one mechanical question: does every item of every released app have an answer? An item is a list
item (bulleted or numbered) that starts with its key in bold. An answer is at least `MIN_WORDS` words after the
key, on its line or the lines indented under it; quoted lines, code blocks, links and struck-through text are not
an answer, and neither is one that still holds `TODO`. "Not run, because ..." is an answer. Whether an answer is
true is the approver's job.

A heading inside the section that names an app of the repository starts that app's part, also when the app is only
mentioned (`#### Checked with <another app>`): an answer counted for the wrong app would pass in silence, while an
answer that is not counted is named in the message, and the author rewords the heading.

Which items a release has (the keys) is computed from git by `tools/release`; this module only compares.
"""

import re

import pr_description as text

TITLE = "release summary"
MIN_WORDS = 3
# the fixed items of every released app, after one item per shipped change
FIXED = ("Rebuild", "Portal properties", "Tests", "Platform run", "Way back")

_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(\*\*|__)(.+?)\2\s*:?\s*(.*)$")
_SHORTCODE = re.compile(r":[a-z0-9_+-]+:")  # an emoji written as `:package:`
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_OS_PACKAGES = re.compile(r"\b(apt-get|apt|apk|yum|dnf|microdnf|zypper)\s+(-\S+\s+)*(install|add)\b")
LOCK_FILES = ("uv.lock", "poetry.lock", "Pipfile.lock", "composer.lock", "package-lock.json", "yarn.lock",
              "pnpm-lock.yaml", "Gemfile.lock", "go.sum", "Cargo.lock", "packages.lock.json")


def _key(raw):
    """A key as it is compared: no link around it, no closing colon, one space between words, lower case."""
    return " ".join(_LINK.sub(r"\1", raw).strip().rstrip(":").split()).casefold()


def _blocks(body):
    """The `Release summary` section as [(heading level, heading text, [lines])]: first the section's own heading
    with the lines before its first sub-heading, under an empty text. None when the description has no such
    section."""
    blocks, level = None, None
    for _, kind, line in text._lines(body):
        heading = text._ATX.match(line) if kind == "text" else None
        if heading:
            depth, title = len(heading.group(1)), heading.group(2) or ""
            if blocks is None:
                if text._title(_SHORTCODE.sub(" ", title)) == TITLE:
                    blocks, level = [(depth, "", [])], depth
                continue
            if depth <= level:
                break
            blocks.append((depth, title, []))
        elif blocks is not None and kind == "text" and not line.lstrip().startswith(">"):
            blocks[-1][2].append(line)
    return blocks


def _named(app_ids):
    """Whether a heading names one of these apps, each as a whole word (`a.b` is not found in `a.b-variant`)."""
    if not app_ids:
        return lambda heading: False
    ids = "|".join(re.escape(app_id) for app_id in sorted(app_ids, key=len, reverse=True))
    return re.compile(rf"(?<![\w.-])(?:{ids})(?![\w.-])", re.IGNORECASE).search


def _owned(blocks, app_id, others):
    """(the app's lines, the lines of no app). A heading that names the app starts its part, one that names
    another app starts that app's part, and any other heading (`#### Changes`, `#### Checks`) belongs to the part
    it stands in. An empty line stands before each block, so text under a heading never continues an item above
    the heading."""
    own, other = _named([app_id]), _named(others)
    its, loose, above = [], [], []  # above: [(heading level, whose part)] of the headings this block stands under
    for level, title, lines in blocks:
        while above and above[-1][0] >= level:
            above.pop()
        whose = True if own(title) else False if other(title) else above[-1][1] if above else None
        above.append((level, whose))
        if whose is not False:
            (its if whose else loose).extend(["", *lines])
    return its, loose


def _answers(lines, keys):
    """key -> the text of its answer, for the list items that start with one of `keys` in bold: the rest of the
    item's line and the lines indented under it. A line that is not indented deeper than the item (a new paragraph,
    another bullet) ends the item, so text that follows an empty item is not read as its answer. A bold bullet
    with another word (`- **Job**: 123` under an answer) is part of the answer."""
    answers, current, depth = {}, None, 0
    for line in lines:
        indent = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
        item = _ITEM.match(line)
        if item and _key(item.group(3)) in keys:
            current, depth = _key(item.group(3)), indent
            answers[current] = item.group(4)
        elif current is not None and indent > depth:
            answers[current] += "\n" + line
        else:
            current = None
    return answers


def check(body, apps, known=()):
    """Problems of a release PR's description, [] when every item has an answer. `apps` is what the PR releases:
    [{"app": id, "version": v, "keys": [...]}]; `known` are the ids of the other apps of the repository, so a
    heading that names one of them is not read as a part of a released app."""
    if not apps:
        return []
    blocks = _blocks(body)
    if blocks is None:
        return ["the description has no section `## Release summary`"]
    problems = []
    for app in apps:
        its, loose = _owned(blocks, app["app"], {*known, *(other["app"] for other in apps)} - {app["app"]})
        lines = its or (loose if len(apps) == 1 else [])  # one app: its heading may be left out
        answers = _answers(lines, {_key(key) for key in app["keys"]})
        missing = []
        for key in app["keys"]:
            answer = answers.get(_key(key))
            if answer is None or len(text._words(answer)) < MIN_WORDS or text._UNFINISHED.search(answer):
                missing.append(key)
        if missing:
            problems.append(f"{app['app']} {app['version']}: no answer for {', '.join(missing)}")
    return problems


def dockerfile_facts(content):
    """What makes a rebuild differ from the live image, read from a Dockerfile's text."""
    images = []
    for line in content.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].upper() == "FROM":
            image = next((part for part in parts[1:] if not part.startswith("--")), "")
            images.append(f"{image} ({'pinned by digest' if '@sha256:' in image else 'not pinned by digest'})")
    return {"images": images, "os_packages": bool(_OS_PACKAGES.search(content))}


def render(apps):
    """The skeleton of the section. `apps`: [{"app", "version", "also": [app ids that run this image],
    "items": [(key, [fact lines])]}]. The author writes the answer after each colon."""
    out = ["## Release summary", ""]
    for app in apps:
        also = f" (and {', '.join(app['also'])}, which run this image)" if app.get("also") else ""
        out += [f"### {app['app']} {app['version']}{also}", ""]
        for key, facts in app["items"]:
            out.append(f"- **{key}**: ")
            out += [f"  > {fact}" for fact in facts]
        out.append("")
    return "\n".join(out)
