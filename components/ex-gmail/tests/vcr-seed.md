# Seed emails for the mailbox tests

`ExtractorTest` and `NestedPartsExtractorTest` are recorded from a person's own Gmail mailbox. They read only the two
emails below: every query is `label:keboola-vcr-test subject:"<seed subject>"`, so no other mail is listed, fetched
or recorded. The tests assert the subject, the body line and the part layout below (`tests/MailboxTestCase.php`).
The ids, the Date header and the sizes come from the mailbox and are written to `tests/fixtures/` when recording.

## Set up once, in the Gmail web app

1. Create the label `keboola-vcr-test` (Settings > Labels > Create new label). Put nothing else under it.
2. Turn the signature off for these emails (signature picker in the compose window: "No signature"). A signature
   puts your name or address into the recorded body, and the tests fail on any email address in the output.
3. Compose in the default rich-text mode (not "Plain text mode"), no formatting, no images, no quoted text.
4. Send both emails **to yourself**. Then select each one (Inbox or Sent) and apply the label `keboola-vcr-test`.
   Check that the search `label:keboola-vcr-test` shows exactly these two conversations, one message each.

## Seed 1: text only (`ExtractorTest`)

- To: yourself
- Subject: `kbc-vcr-seed-plain`
- Body (one line): `VCR seed message for the Gmail extractor tests.`
- No attachment.

Expected: one message; headers `Subject` = `kbc-vcr-seed-plain` and `Date`; a `text/plain` and a `text/html` part at
the top level (part ids `0` and `1`), both containing the body line.

## Seed 2: text and an attachment (`NestedPartsExtractorTest`)

- To: yourself
- Subject: `kbc-vcr-seed-nested`
- Body (one line): `VCR seed message for the Gmail extractor tests.`
- Attachment: a text file `kbc-vcr-seed.txt` with the single line `VCR seed attachment.`

Expected: one message; headers `Subject` = `kbc-vcr-seed-nested` and `Date`; the text parts nested in the
alternative part (part ids `0.0` text/plain and `0.1` text/html), both containing the body line. The attachment has
no inline data, so it is not in `parts.csv`.

## Before recording

- A token of this mailbox with scope `https://www.googleapis.com/auth/gmail.readonly` (offline access), in the
  git-ignored `.env` of this folder: the token response JSON (plus `created`) as
  `ENV_GMAIL_EXTRACTOR_ACCESS_TOKEN_JSON`, its two values as `ENV_GMAIL_EXTRACTOR_ACCESS_TOKEN` and
  `ENV_GMAIL_EXTRACTOR_REFRESH_TOKEN` (the proxy redacts them), and the OAuth client as `ENV_GMAIL_EXTRACTOR_APP_KEY`
  and `ENV_GMAIL_EXTRACTOR_APP_SECRET`. Within the hour after minting, the access token alone is enough and the client
  values can be placeholders. Record: `VCR_MODE=record docker compose run --rm tests-vcr`.
- After recording, review the cassettes and `tests/fixtures` (`tools/component cassettes ex-gmail` and the cassette
  validator) before committing: only the two seed emails, no address, no header value except Subject, Date and
  Content-Type.
