#!/usr/bin/env bash
# Creates (or updates) the workflow labels in the current GitHub repository.
set -euo pipefail
gh label create triage         --color FBCA04 --description "New, not yet assessed by the architect; do not implement" --force
gh label create backlog        --color 0E8A16 --description "Approved spec, ready for an agent to take" --force
gh label create needs-decision --color D93F0B --description "Waits for a human decision" --force
gh label create decision       --color 5319E7 --description "Recorded team decision" --force
gh label create blocked        --color B60205 --description "Waits for another issue or an outside event" --force
