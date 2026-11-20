## Parameters
* **Username** (required): Fill in your Bitbucket username.
* **Password** (required): Fill in your Bitbucket Password or App Password. Creation of [App Password](https://confluence.atlassian.com/bitbucket/app-passwords-828781300.html) is mandatory if you're using Multi-factor authentication. It will be automatically ciphered.

**Note**: It's possible that you'll need Bitbucket Admin privileges to extract all of the data from the scope.

Extractor is storing data in KBC [incrementally](https://developers.keboola.com/extend/generic-extractor/incremental/).

**Hint**: As extractor is working incrementally and it extracts pull requests and their activities to different tables according to current request state, you'll end up with some kind of duplicate rows across these tables (i.e. pull request once open and saved to KBC can be saved again as merged request). Keep that in mind and deduplicate the data easily in the Transformations.
