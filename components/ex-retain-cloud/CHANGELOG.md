# Changelog

## Unreleased

- When a paged window returns fewer rows than expected after window-level retries (for example, when rows are deleted from the source table mid-fetch), the extractor now re-creates the paged result set and retries the table fetch up to 3 attempts total before failing.

## 0.1.4

- When the API returns the same primary key more than once in one run, the extractor now keeps the last row for that key and keeps the primary key, with a warning in the job log. Before, it removed the primary key from the output table, and the next run failed on duplicate key values. A run with an empty key value still loads without a primary key, as before.
- Catch-up: the folder now holds the code of the live tag 0.1.3 (row keys match schema columns case-insensitively, so tables whose keys differ only in letter case no longer load empty values). Version set to the live tag; nothing new is released.
