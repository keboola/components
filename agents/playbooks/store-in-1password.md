---
name: store-in-1password
description: "Store a component's test access in 1Password. Use when you gained access you lacked - the user handed you a key, token, login or app ID (in a local .env, a secrets.json, a test configuration) and it works - also unasked, as soon as it works; and when the user asks to store or update a credential or its notes. For a whole folder's existing CI secrets: move-ci-secrets."
argument-hint: <folder> [<folder>...]
---

# store-in-1password: test access never stays on one computer

Arguments: `$ARGUMENTS`, the folders under `components/` that use the credential. The format of the item:
`docs/testing.md`, "Where CI secrets come from", "The items". Used on its own, and as a step of `move-ci-secrets`
and `rotate-credential`.

**Why.** Access a person got for a component (a sandbox token, a test account, a shared admin login) lives in
their `.env` until their laptop or their job ends; then the next person starts from zero. So every credential a
component's tests or recordings need gets an item in the vault, with how to get it again and whom to ask. Agents
never run `op` and never see a value: the agent writes the command and the notes, the human runs it and pastes the
value in the 1Password app.

**When, unasked.** The user handed you access during other work (recording, a live call, a test configuration): as
soon as it works, finish the step you are in and say "this access is not in 1Password yet; I will prepare its
item". Not for access the user just took from 1Password, and not for access to tools (GitHub, Keboola stacks).

## 1. Is it there already

- Ask the user first: "did you take it from 1Password?" If yes, and the item names this folder: done. If the item
  lacks the folder's tag, the notes or the way to renew: extend it (steps 2 to 4).
- Otherwise `tools/component secret-sources list <folder>` for each folder (from a clean checkout of `main`, with
  1Password unlocked by the human): items with the tag, with titles, IDs, tags, field labels and notes, never a
  value.
- An item without the tag or in another vault: give the human a title search that prints no values, e.g.
  `op item list --format json | jq -r '.[] | select(.title | test("<word>"; "i")) | "\(.id)  \(.vault.name)  \(.title)"'`.
- Found one: extend it (tags, notes, a field) instead of creating a second one. In another vault: create the
  item here and link the old one by title, item ID and vault in its notes.

Done when every folder's tag is checked and the user has answered or run the title search: no item, or the one to
extend.

## 2. The command

Write a script into `.scratch/` that the human runs, and show it. A new item:

```bash
op item create --vault aunaey3g5isrfynnjn77khwpa4 --category "API Credential" \
  --title "<System> <what> (<folder>[, <folder>])" \
  --tags "component:<folder>[,component:<folder>][,ci:never]" \
  "notesPlain=$(cat <notes.md>)" \
  "credential=REPLACE-WITH-<WHAT>" \
  --format json | jq -r '"item id: \(.id)  title: \(.title)"'
```

An existing item: `op item edit <item id> --vault aunaey3g5isrfynnjn77khwpa4` with the notes, new fields and the
whole tag list (`--tags` replaces it).

- **Category:** `API Credential` (field `credential`) for a key, token or ID; `Login` for a user and password;
  more values: one concealed field each (`"<label>[concealed]=REPLACE-WITH-<WHAT>"`).
- **Tags:** one `component:<folder>` per folder that uses it; `ci:never` when no GitHub secret will ever copy it
  (a production value, an admin login).
- **Notes:** in a file next to the script, with every part the item format asks for. `How to get / renew`: the
  steps exactly as the human did it (the form, the values entered, where the value arrived); ask for what you did
  not see. `Whom to ask` and `Created by`: ask the human. Never a value, never a phone number or other personal data
  beyond a team address.
- **Placeholders:** every field the agent cannot fill gets `REPLACE-WITH-<WHAT>`.

Done when the script and its notes file are in `.scratch/` and shown to the human, every field has a placeholder
and no part of the notes is empty without a reason written in it ("unknown").

## 3. The human fills it

The human runs the script; it prints only the item ID. They open the item in the 1Password app and overwrite each
placeholder. A tool that later reads a field (`op read --no-newline <ref> | <consumer>`) must refuse the
placeholder, so a forgotten field fails loudly.

Done when the human has sent the item ID and said the placeholders are overwritten.

## 4. Check and hand on

`tools/component secret-sources list <folder>`: the title, the item ID, every tag, the field labels and the notes
as intended. Report the item ID and the reference of each field (`op://aunaey3g5isrfynnjn77khwpa4/<item id>/<field>`)
to the human and on the task's issue, with its state: `prepared` (item exists), `filled` (the human confirmed),
`proven` (a consumer used it with success).

Should CI use it? Then it continues with `set-ci-secret`. A folder without a `ci-<folder>` environment needs one
created by a human first.

Done when the item shows every intended tag, field label and note, and the human has the ID, the references and
the state.
