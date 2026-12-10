"""What a folder has for testing a change, for the `tests:` line of `tools/component info`. Facts only, no verdict:
which change they cover is the agent's judgment (docs/testing.md, "Test access"). Never needs 1Password; reads
names from GitHub, never a value. When GitHub cannot answer, the state is "unknown" and `info` still works.
"""

import cassette_check
import secret_sources


def access_facts(root, folder, folder_path, sources, runner=secret_sources._run):
    """{environment: exists|none|unknown, why, secrets: n or None, with_source: n or None, cassette_places: n};
    a place is a test case (or a test folder) with recorded HTTP. A source counts only when it is well formed."""
    tests = folder_path / "tests"
    places = set()
    for path in cassette_check.folder_files(folder_path):
        parts = path.relative_to(tests).parts
        if "cassettes" in parts[:-1]:
            places.add(parts[: parts.index("cassettes")])  # one functional case, or one unit test folder
    facts = {"environment": "unknown", "secrets": None, "with_source": None, "cassette_places": len(places)}
    facts["why"] = None
    try:
        repo, facts["why"] = secret_sources.repo_name(root, runner)
        if not repo:
            return facts
        environment = f"ci-{folder}"
        facts["environment"], facts["why"] = secret_sources.environment_state(root, repo, environment, runner)
        if facts["environment"] == "exists":
            now = secret_sources._changed(root, environment, repo, runner)
            if now is not None:
                missing, _, malformed = secret_sources.coverage(now, sources)
                covered = [name for name in now if name not in missing and name not in malformed]
                facts["secrets"], facts["with_source"] = len(now), len(covered)
    except OSError as error:  # gh is not installed: `info` still works
        facts["why"] = str(error)
    return facts


def describe(folder, facts):
    """One line for `info`."""
    environment = f"ci-{folder}"
    if facts["environment"] == "exists":
        if facts["secrets"] is None:
            env = f"{environment} exists (cannot list its secrets)"
        else:
            env = f"{environment} has {facts['secrets']} secret(s), {facts['with_source']} with a source in 1Password"
    elif facts["environment"] == "none":
        env = f"no {environment}"
    else:
        env = f"{environment} unknown ({facts.get('why') or 'GitHub did not answer'})"
    return f"tests: {env}; VCR cassettes in {facts['cassette_places']} test case(s) or folder(s)"
