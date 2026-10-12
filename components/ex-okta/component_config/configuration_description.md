
## Authorization configuration
 - Organization url (org_url) - [REQ] see Sample Configuration for example
 - API Token (#api_token) - [REQ] API Key to Authenticate the connection with Octa.


## Okta Extractor configuration
 - Endpoint (endpoint) - [REQ] Endpoint of Octa from which data will be fetched
 - Search (search) - [OPT] Refer to <a href=https://developer.okta.com/docs/reference/api/users/#list-users-with-search>Okta Docs</a> for query syntax.
 - Sync Mode (sync_mode) - [OPT] Full Sync downloads all data from the source every run, Incremental Sync downloads data updated since the last run time.
 - Storage Table Name (output_table_name) - [REQ] Name of the table stored in Storage.
 - Load Type (load_type) - [REQ] If Full load is used, the destination table will be overwritten every run. If incremental load is used, data will be upserted into the destination table. Tables with a primary key will have rows updated, tables without a primary key will have rows appended.
 - Primary Keys (primary_keys) - [OPT] List of primary keys separated by commas e.g. id, other_id. If a primary key is set, updates can be done on the table by selecting incremental loads. The primary key can consist of multiple columns. The primary key of an existing table cannot be changed.
