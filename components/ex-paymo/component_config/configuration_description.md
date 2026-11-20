## Parameters
* **API Token** (required): Fill in your [Paymo API Token](https://github.com/paymoapp/api/blob/master/sections/authentication.md#api-keys).
* **Days ago** (required): How many days back will be the data extracted (doesn't work with *Full IDs* template).

Extractor is storing data in KBC [incrementally](https://developers.keboola.com/extend/generic-extractor/incremental/).

**Note**: As extractor is storing data incrementally and Paymo API isn't returning deleted entries, you can end up with entry records in KBC Storage which are not presented in your Paymo App any more. We suggest to set up two configurations where one will use Full IDs template, which is getting all current entries and then you're able to mark/remove deleted records in the transformation via IDs comparison.
