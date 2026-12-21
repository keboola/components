---
name: add-1password-item
description: "New credential into 1Password. Use when the user has a new key, token, app ID or login for a component and wants it stored, or asks to create a 1Password item for it. For moving existing secrets from CI to 1Password: move-ci-secrets."
argument-hint: <folder> [<folder>...]
---

# add-1password-item: a new credential gets its item in 1Password

Arguments: `$ARGUMENTS`, the folders under `components/` that use the credential. The format of the item:
`docs/testing.md`, "Where CI secrets come from", "The items". This playbook only creates the item; to point CI at
it (`ci.secret_sources`, `tools/component secret-sources set`) continue with `move-ci-secrets`, step 5.

**Why this way.** Agents never run `op` and never see a value: the agent writes the command, the human runs it and
pastes the value in the 1Password app, so the value never passes a shell, a file or the conversation.

## 1. Does an item exist already

- `tools/component secret-sources list <folder>` for each folder (from a clean checkout of `main`): the items with
  its tag, with titles, IDs, tags, field labels and notes, never a value.
- An item without the tag or in another vault: give the human a title search that prints no values, e.g.
  `op item list --format json | jq -r '.[] | select(.title | test("<word>"; "i")) | "\(.id)  \(.vault.name)  \(.title)"'`.
- Found one: extend it (tags, notes, a field) instead of creating a second one. In another vault: create the
  item here and link the old one by title, item ID and vault in its notes.

Done when every folder's tag is checked and the human has run the title search: no item, or the one to extend.

## 2. The command

Write a script into `.scratch/` that the human runs, and show it:

```bash
op item create --vault aunaey3g5isrfynnjn77khwpa4 --category "API Credential" \
  --title "<System> <what> (<folder>[, <folder>])" \
  --tags "component:<folder>[,component:<folder>][,ci:never]" \
  "notesPlain=$(cat <notes.md>)" \
  "credential=REPLACE-WITH-<WHAT>" \
  --format json | jq -r '"item id: \(.id)  title: \(.title)"'
```

- **Category:** `API Credential` (field `credential`) for a key, token or ID; `Login` for a user and password;
  more values: one concealed field each (`"<label>[concealed]=REPLACE-WITH-<WHAT>"`).
- **Tags:** one `component:<folder>` per folder that uses it; `ci:never` when no GitHub secret will ever copy it
  (a production value, an admin login).
- **Notes:** in a file next to the script, in Markdown, with the parts the item format asks for; the steps to get
  or renew the credential exactly as the human did it (the form, the values entered, where the value arrived).
  Never a value, never a phone number or other personal data beyond a team address.
- **Placeholders:** every field the agent cannot fill gets `REPLACE-WITH-<WHAT>`.

Done when the script and its notes file are in `.scratch/` and shown to the human, and every field has a
placeholder.

## 3. The human fills it

The human runs the script; it prints only the item ID. They open the item in the 1Password app and overwrite each
placeholder. A tool that later reads a field (`op read --no-newline <ref> | <consumer>`) must refuse the
placeholder, so a forgotten field fails loudly.

Done when the human has sent the item ID.

## 4. Check

`tools/component secret-sources list <folder>`: the title, the item ID, every tag, the field labels and the notes
as intended. Report the item ID and the reference of each field (`op://aunaey3g5isrfynnjn77khwpa4/<item id>/<field>`)
to the human and on the task's issue. Whether a placeholder was overwritten cannot be seen without a value: ask the
human, or let the first consumer's placeholder check tell.

Done when the item shows every intended tag, field label and note, and the human has the ID and the references.
