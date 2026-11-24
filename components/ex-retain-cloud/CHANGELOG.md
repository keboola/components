# Changelog

## Unreleased

- When the API returns the same row twice in one run, the extractor now keeps one copy and keeps the primary key. Before, it removed the primary key from the output table, and the next run failed on duplicate key values. Rows that share a key but differ still load without a primary key, as before.
- Catch-up: the folder now holds the code of the live tag 0.1.3 (row keys match schema columns case-insensitively, so tables whose keys differ only in letter case no longer load empty values). Version set to the live tag; nothing new is released.
