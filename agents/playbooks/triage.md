---
name: triage
description: Judge a task before anyone builds it - a Linear or Jira ticket (key or URL) or a task stated in chat. Runs the architect on the real need, the architecture and the accepted ADRs, and returns a verdict (Build, Solve differently, Don't build, Needs a decision) with a spec ready for ship-task. Use for "triage CFTL-123", "should we build this", "is this worth doing", and before ship-task on any task without a spec.
argument-hint: "<ticket key | ticket URL | task text> [slug=<slug>] [architect=strong]"
---

# triage: is this worth doing, and how

Arguments: `$ARGUMENTS`. Trailing `key=value` tokens are options; everything before them is the task: a ticket key
(`CFTL-123`), a ticket URL, or the task in plain words. `slug` sets the slug (default below); `architect` is the tier
of the architect sub-agent (default `strong`, see `agents/README.md`).

**Why.** A ticket says what someone asked for, not always what they need. Work that starts from the literal ask, or
from a patch someone attached, ships the wrong change or a change that breaks other configurations. Triage is the
one place where the task is challenged before code is written.

## Authorization

Invoking this playbook is the human's request to read the ticket and its comments with the tracker tools you have,
and to write the spec to a local file. It never authorizes code changes, writing to the ticket, or setting an ADR
to Accepted. Post the verdict to the ticket only when the human asks for it.

## 1. Read the task

- **Ticket:** read it with the tracker tools of your session (Linear or Jira). Include comments, linked tickets and
  attachments. No tracker access: ask the human to paste the text.
- **Task in chat:** use the human's words as they are.
- Slug: the `slug` option, else the ticket key in lower case (`cftl-123`; for a URL, the key in it), else a short
  name from the task (`ex-foo-retry`).
- Earlier triage of the same task: `.dev/tasks/<slug>/spec.md` in the main checkout. When it exists, give it to the
  architect with the instruction to re-triage: what changed since its fingerprint.

## 2. Architect

Start one sub-agent with role `architect` at tier `<architect>`:

```
Your role file: <abs path>/agents/roles/architect.md (read and follow it)
Task: <ticket key/URL or "stated in chat">
Task text: <title, description, comments, linked tickets; verbatim>
Base branch: <base> at <origin/base short sha>
[Previous spec: <path>; re-triage it.]
```

Without sub-agents, do the assessment yourself in a separate, deliberate pass with the role file as instructions.

## 3. Save and report

Save the architect's report to `.dev/tasks/<slug>/spec.md` in the main checkout (gitignored; `ship-task` reads it).

To the human, in their language and plain words: the verdict, the real need in one sentence, why, and for Build the
size and the next step (`ship-task <slug>`). For Needs a decision: the question, the options and the recommendation.
Offer a short comment for the ticket; post it only on a yes.
