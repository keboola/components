# Credentials: principles and cases

Reference, not a skill: `move-ci-secrets`, `rotate-credential` and their building blocks point here when a folder
does not look like their steps.

## Principles

The steps were written from a few folders; others will not look like them. What holds for every folder:

1. Know how a secret is used before you look for its value.
2. Identify a credential at the system it logs in to; a title or a valid login proves nothing about which one it is.
3. A value never reaches a screen, a log or a file.
4. Back up, then prove before `set`, one secret at a time; prove live after.
5. Renew at the source rather than guess; add next to the old credential, never replace it, until the new one is
   proven.
6. Least privilege, and nothing shared that does not have to be.

## Nothing found, or nothing left

If the folder has no environment, and no test configuration or test account can be found or the ones found no
longer work, there is nothing to move. Do not build a new test environment on
your own: evaluate one and propose it to the human. The proposal says:

- what the tests need from it (from the configuration model: which system, which resources, which rights), and
  the test configuration that will use it (in which Keboola test project, with test data only);
- where it can live: a team-owned account, a free tier, a vendor sandbox or trial, an account we already pay for;
- what it costs per month, and who owns it and pays for it (a team, not a person);
- how it is recreated and how its credentials are renewed;
- the risks: no customer data in it, ever; what breaks when the trial or free tier ends.

The same proposal fits one way to log in that has no test environment, in a folder that has others.

The human decides. Only after a yes: build it in a team-owned account, store its credentials in the folder's
item with the recreate and renew steps in `How to renew`, and name the owning team in `Whom to ask`. Then create
the test configuration with that credential and prove it by one job of the test configuration; if you may not
write to the test project, hand that step to the human and report the environment as built, not verified. Example of
what worked: a cloud storage extractor had no credentials anywhere; it got a new storage account in a team-owned
cloud subscription, in a resource group of its own named after the folder, so it is easy to find and to delete.
The private CI secrets doc names the team's accounts; never copy their names into this repository.

## Cases

Cases to expect, most of them not tried yet (when you meet one, add what worked to the table in a kit PR):

| Case | What changes |
|---|---|
| OAuth refresh token | an ordinary credential that expires: CI reads a fixed value and never writes one back, so the token in the environment is one that survives repeated use; store its value like any other, and write into the notes when it expires and how to authorize again. An OAuth **access** token (valid about an hour) in an environment is dead or unused: report it as unused |
| Cloud key (AWS access key, GCP service account JSON, Azure service principal) | the provider lists the keys by ID and last use: that is the identity check; create a second key instead of touching the first; scope it to the test resources |
| Database password on a test server | no fingerprint to compare: a new user or a new password proven by the live test; check who else logs in first |
| No audit log, no key list | say so; only the live test can decide, so plan for a quick way back |
| The account belongs to a vendor, a partner or a person outside the team | do not renew anything; ask the owner, write the owner into `Whom to ask` |
| The system behind a secret is gone (host does not resolve, account closed) | the secret is dead: report it, do not map it |
| A credential only in a test configuration of a Keboola test project (no GitHub secret at all) | the configuration is its only copy and nobody can read it back: issue a new credential at its system, store it in the folder's item, then put it into the configuration; write the project and configuration into `How to renew` |
| The test environment was made by a person who left, or lives in an account that was deleted | nothing to recover: evaluate and propose a new one ("Nothing found, or nothing left" above); build it only after the human's yes |
| The test environment is alive but belongs to another team (only our access or our credential is gone) | do not build a second one: ask its owner for access and a new credential, and write the owner and the access a person needs into the notes |
| A way to log in that never had a test environment | name it in the report; it does not block the release by itself. If the release changes it, propose a test environment for it the same way ("Nothing found, or nothing left" above) |
| Tests already fail for another reason | "live verified" cannot be reached: state "uploaded, not verified" and name the blocker |
| One account used by several folders | one shared item with a tag per folder; `set` for every folder in `Used by`; renew only with all of them in view |
| A folder with several apps | still one item and one tag for the folder; the token gets access to each of its apps |
| A folder with its own workflow (live or record mode) | that workflow reads the environment too: run it as part of the live proof |
| A folder in a repository that holds this kit as `public/` | run everything from that repository's root; its folder names stay out of this repository |

**Stop and ask the human** when a step would change something others use (a shared user, a shared token, a key
slot that is taken), when you cannot tell which credential a secret is, or when the way back after `set` is not
clear. A wrong guess here breaks other people's CI and cannot be undone from GitHub.

