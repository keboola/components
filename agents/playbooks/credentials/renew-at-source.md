# Renew a credential at its source

A building block, not a skill: `move-ci-secrets` (a value that cannot be found or proven) and `rotate-credential`
read it. Cases by kind of credential: `agents/playbooks/credentials/cases.md`.

**Why.** A guessed value is a broken CI or a broken production run. A new credential issued at the system it logs
in to is known by construction; issued next to the old one, everything that still uses the old one keeps working
until it is switched.

## Steps

1. **Who issues it, and who may.** The system's admin page, a vendor form, a Keboola project's token list. If the
   account belongs to another team, a vendor, a partner or a person outside the team: do not renew anything; ask
   the owner, and write the owner into `Whom to ask`.
2. **Issue the new one next to the old one.** A second key in a free slot, a second token, a new user; never
   overwrite or delete the old one here. If the system allows only one (a single key slot, an app ID a vendor
   issues): say so, and plan the switch so that the time with the old one dead is as short as possible.
   - **A Keboola Storage token:** one per folder, never shared: named `CI <folder>`, access to the folder's
     components only, read or write only on the buckets its test configuration uses, no bucket management
     (`docs/testing.md`, "A Keboola Storage token belongs to one folder").
   - Least privilege for everything else too: scoped to the test resources.
3. **The value goes straight into 1Password.** The human pastes it into the item (`store-in-1password`, a new
   field or the placeholder of an existing one); a creating command may pipe into `op item edit`, never into a
   file, a log or the screen.
4. **Write how it was done** into the item's `How to get / renew`, exactly as done (the page, the form, the values
   entered), and `Created by` (who, when).

Done when the new credential is in the item, the old one still works, and the notes say how to do it again.
