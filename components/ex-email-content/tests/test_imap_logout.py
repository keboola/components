import imaplib
import unittest

from keboola.component.exceptions import UserException
from test_component import _ImapFetchTestBase


class TestImapLogoutFailure(_ImapFetchTestBase):
    """A connection lost at logout must not fail a run that read everything, but a lost read must."""

    def test_logout_failure_after_complete_read_only_warns(self):
        fetcher = self._fetcher()
        fetcher._imap_client.logout.side_effect = imaplib.IMAP4.abort("command: LOGOUT => socket error: EOF")
        self._fetch(fetcher)
        with self.assertLogs(level="WARNING"):
            fetcher.close()

    def test_logout_failure_after_interrupted_read_fails(self):
        # Guards against data loss: fetch() swallows imaplib errors, so without this the
        # run would succeed with e-mails missing.
        fetcher = self._fetcher(imaplib.IMAP4.abort("command: UID => socket error: EOF"))
        fetcher._imap_client.logout.side_effect = imaplib.IMAP4.abort("command: LOGOUT => socket error: EOF")
        self._fetch(fetcher)
        with self.assertRaises(UserException) as cm:
            fetcher.close()
        self.assertIn("was lost while reading messages", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
