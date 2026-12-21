---
name: rotate-credential
description: "Rotate a component's credential: a new one next to the old, every user switched and proven, then the old one revoked. Use for \"rotate X\", \"renew the token of X\", a credential that expires or leaked - for CI secrets, test accounts and production values (an image parameter) alike."
argument-hint: <folder> [<credential>]
---

# rotate-credential: replace a credential without breaking whoever uses it

Arguments: `$ARGUMENTS`. `<folder>` is a folder under `components/`; `<credential>` names the field or the secret
(default: ask the human which one).

**Why.** A credential is used in more places than anyone remembers: CI, a test configuration, a colleague's
`.env`, a production parameter. Revoke it before every one of them switched and something breaks; switch without
proof and the break shows only days later. So: list every user first, add the new credential next to the old one,
switch and prove each user, revoke last, and prove the old one is dead.

## Authorization

Invoking it **is** the request to list users (secret names, configurations, login history; never values), write
scripts and notes into `.scratch/`, and open a draft PR. Each needs the human's yes in this session: issuing a
credential, `set` and `restore`, changing a production parameter, revoking the old one. Never print, log or store a
value.

## 1. Every user of the credential

Start from the item in the vault (`tools/component secret-sources list <folder>`): `Used by`, the copies outside
GitHub its notes name. Then check, do not trust the notes: `ci.secret_sources` of every folder pointing at the
field, test configurations with the same `#` parameter, the system's login history or key list (who else logs in,
`agents/playbooks/credentials/find-credentials.md`, "Which credential is it"). A production value: every stack it
is set on.

Done when every user is listed with how it gets switched and how its switch is proven; a user nobody can switch
(a colleague's laptop) is named, with whom to tell.

## 2. The new credential

`agents/playbooks/credentials/renew-at-source.md`. Then `store-in-1password` updates the item: a new field next to
the old one, or the human overwrites the value when the old one is still in another field or another place for
the way back.

Done when the new credential is in the item and the old one still works.

## 3. Switch and prove each user

- **CI secrets:** `set-ci-secret` for each folder that points at it.
- **A test configuration:** put the new value in, run one job, see it succeed.
- **A production value** (an encrypted image parameter on each stack): the encryption and the stack's API as the
  component's docs say; a human with the rights sets it. Prove it on each stack with a run that needs it (a sync
  action in a test project), through the masking the component needs (an error message may contain the value).
  A release in a freeze window: `~/dev/keboola/AGENTS.md`.
- **People's local copies:** tell them; they take the value from 1Password.

Done when every user from step 1 is switched and proven, or named as not switched with the reason.

## 4. Revoke and prove

- Revoke the old credential only after step 3 is complete; the human does it or says yes.
- Prove the old one is dead: one call with it that fails for the reason "unknown or revoked credential", not for
  another reason. If no call can be made without the value passing a screen, say so and let the human run it.
- Write the rotation into the item's notes (`History`: date, why, who) and remove the old field.

Done when the old credential is revoked, a call with it fails, and the notes say so. Report: the users and their
state, what was revoked, what is left.
