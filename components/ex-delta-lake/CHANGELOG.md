# Changelog

## Unreleased

### Added
- **Option "DuckDB Version" (1.2 or 1.3).** With 1.3 the load types that read the table directly can read Delta
  tables with V2 checkpoints, which Databricks now creates by default. On 1.2 they fail with `Unsupported
  ReaderFeatures ["V2Checkpoint"]` or `Invalid Checkpoint`. A configuration without the option stays on 1.2, so
  existing configurations run as before. The result of the load type "Databricks SQL Query" is the same on both versions.
- With 1.3, a Custom Query that uses a column named `at`, `lambda` or `unpack` must write it in double quotes
  (`"at"`): DuckDB 1.3 reads these words as keywords. The error of such a query says so. The load type "Select Columns"
  quotes them itself.
- With 1.3, CSV output of columns of type list, struct, map and union keeps the text that 1.2 writes (for example
  `[ACME, Inc., Widgets]`). DuckDB 1.3 alone would add quotes around some of the strings.
- Clearer errors: a table with V2 checkpoints read on 1.2 says to set "DuckDB Version" to 1.3. A table with catalog
  commits (Delta feature `catalogManaged`) says that it cannot be read directly and to use "Databricks SQL Query".

### Fixed
- **Columns to extract: a column named as a SQL keyword can be selected.** Names such as `order` or `left` failed
  with a syntax error. They are now quoted in the query. Other entries of the list are used as before.

## 0.2.4

### Changed
- In debug mode the Databricks SDK no longer writes its API requests and answers into the job log. Version 0.2.3
  replaced the credentials it found in them; now the SDK's debug output is left out as a whole, so nothing in it can
  be missed. No longer in the log of a debug run: the table description from Unity Catalog, the text and id of a
  statement, the host of a result link of a "Databricks SQL Query", the workspace metadata, and the SDK's lines about
  authentication and retries. What stays: the component's own debug lines, the request lines of the HTTP library for
  the calls to Databricks (method, path and status), and the SDK's records of info level and above.

## 0.2.3

### Fixed
- In debug mode the temporary storage credentials of a table no longer reach the job log. With Unity Catalog the
  Databricks SDK logged the answer that carries them, each value up to its first 96 characters: the start of the
  Azure SAS token, and for AWS the whole access key id and secret key and the start of the session token. The
  values are now replaced in the SDK's debug output, and so are the headers that come with a result link of a
  "Databricks SQL Query". A log message of the SDK that cannot be checked is left out, with one line saying so.

## 0.2.2

### Fixed
- In debug mode the presigned links of a "Databricks SQL Query" result no longer reach the job log: the HTTP
  library logged the request line of each download (path and signature), and the Databricks SDK the first 96
  characters of each link. In the SDK's debug output only scheme, host and port of a link stay visible.

## 0.2.1

### Fixed
- **Runs on stacks without internet access.** The DuckDB extensions (`azure`, `delta`, `httpfs`) are now part of
  the image. Before, every job downloaded them from `extensions.duckdb.org` and failed with `Failed to download
  extension "azure"` (or `httpfs`, `delta`) where that site is not reachable. Nothing changes for stacks with
  internet access; another extension a Custom Query needs is still downloaded there, as before. The image is
  about 140 MB larger.

## 0.2.0

- Catch-up: the folder now holds the code of the live tag 0.1.1 (dependencies pinned to the majors the image ships with). Version set to the live tag; nothing new is released.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.

**[CFTL-872] Azure storage endpoint on a non-default port**

### Added
- **Azure Storage Port** (`abs_port`, optional): the port of an Azure storage endpoint that is not
  reachable on 443 (for example a private endpoint or gateway). It applies to Azure Blob Storage in
  both access methods and is ignored for AWS S3 and Google Cloud Storage. With Unity Catalog, a port
  in the storage URL returned by Databricks takes precedence over this field.
- `unity_catalog_url` now documents that it accepts a port (`https://<workspace-host>:<port>`). This
  already worked before; only the description is new.
- **Debug logging** for the Azure storage path (`debug` parameter): the URL and credential type that
  Unity Catalog returned, the extracted account name, the `delta_scan` source URI and the explicit
  `BlobEndpoint`. The SAS token is never logged, only its length.
- **Azurite integration test** (`scripts/azurite_test.sh`, run in CI): a real `delta_scan` against
  Azurite over HTTPS on port 10010. It fails if a DuckDB or extension upgrade stops honouring the port.

### Fixed
- **Unity Catalog tables on an Azure storage endpoint with a non-default port.** The delta log was
  read, but the parquet files failed with `AzureBlobStorageFileSystem could not open file ... Could not
  connect to server`, because the `abfss://` (DFS) route drops the port and dials 443
  (duckdb/duckdb-azure#77). When a port is in effect, the component now reads the same data as
  `az://<container>/<path>` and pins `BlobEndpoint` (with the port) in the DuckDB Azure secret. Both
  readers of a `delta_scan` honour it: the azure extension reads `BlobEndpoint` directly, and
  duckdb-delta forwards it as the `azure_endpoint` of its Rust object_store.
- **Service principal (OAuth M2M) on a workspace URL with a port.** Every call timed out after
  5 minutes. The Databricks SDK takes the OIDC endpoints from the workspace metadata, which names the
  host without the port, so it requested the token on port 443. When `unity_catalog_url` has a port,
  the component now requests the token from `<unity_catalog_url>/oidc/v1/token`, also when the URL
  is entered without `https://`. Without a port, the SDK default is unchanged.
- **Databricks errors in a job are now user errors with the Databricks message.** Before, an API
  error (for example a missing table) or a rejected login (`invalid_client`) ended the job as an
  internal error. When Unity Catalog rejects the request for temporary credentials of a table, the
  message now names the table types it does not support (Delta Sharing / Marketplace tables, views, tables
  with row filters or column masks) and points to the 'Databricks SQL Query' load type. A denied
  credential request names the `EXTERNAL USE SCHEMA` privilege. Sync actions already showed the
  Databricks message and are unchanged.
- **Table preview and column list in "Databricks SQL Query" mode.** Both failed with
  `Path does not exist: "None/"`, because that mode skipped the storage credentials. Table preview
  now loads the credentials of the selected table. The column list (Primary key, "Re-load columns")
  now lists the columns of the query result: it asks the warehouse for them (`DESCRIBE QUERY`) without
  running the query. Duplicate column names (a join without aliases) are listed under the names they get in the
  output (`id`, `id_1`). A query result with no rows now keeps such duplicate columns too, as a result with rows
  does (before, only the first `id` was kept). Previews and the column list count their time limit from the submission of the
  statement, so they stay inside the 30-second limit of a sync action. The time limit of a job is unchanged.
- **Custom Query errors.** An invalid query (for example a full `catalog.schema.table` name, which
  DuckDB reports as `Catalog ... does not exist`) failed the job with an internal error. It is now a
  user error. When the query does not use `in_table`, the message explains to use `in_table` or the
  "Databricks SQL Query" load type.
- **Custom Query ending in `FROM in_table`.** A job replaced `in_table` only when a space followed it,
  so `SELECT * FROM in_table` worked in Query preview but failed in the job. The job and the preview
  now resolve `in_table` the same way, also when a line break follows `FROM`. The text `from in_table`
  inside a string literal (also `$$...$$` and `E'...'`), a quoted identifier or a comment is left as it is
  when the query has the placeholder outside them. A query that defines its own CTE called `in_table` is
  resolved exactly as in 0.1.1 (also `"in_table"` in quotes or with a comment before `AS`); a CTE only mentioned
  in a comment or a string does not count.

### ⚠️ Backward compatibility
- Opt-in only. Without a port (field empty and no port in the Unity Catalog URL), the connection
  string and source URI are identical to 0.1.1, so existing configurations read exactly as before.
- A malformed Unity Catalog storage URL now fails with a user error instead of an internal error.
- An invalid port in the Unity Catalog URL now fails with a user error instead of an internal error.
- Custom queries that already worked resolve `in_table` exactly as before. Only queries that failed
  before now run or fail with a user error.

## [CFTL-719] Service principal auth + Databricks SQL query mode

### Added
- **Service principal (OAuth M2M) authentication** for Unity Catalog, as an alternative to the
  personal access token (PAT). PAT remains the default, so existing configurations are unaffected.
- **Databricks SQL query mode** (`workspace_query`): runs a custom SQL query on a Databricks SQL
  warehouse (selected per row) so multiple Unity Catalog tables can be joined. Results are streamed
  back via Cloud Fetch (`EXTERNAL_LINKS` + `ARROW_STREAM`).

### Fixed
- CSV output type mapping: parametrized/aliased DuckDB types are now handled — `DECIMAL(p,s)` and
  `FLOAT` columns were previously exported as `STRING`. Precision/scale (and varchar length) are now
  preserved (e.g. `DECIMAL(4,2)` → `NUMERIC(4,2)`).

### ⚠️ Backward compatibility
- The type-mapping fix changes decimal/float output columns from `STRING` to `NUMERIC`/`FLOAT` for
  **all** data-selection modes. An existing **incremental** configuration whose destination table was
  created with these columns as `STRING` may hit a type mismatch against the already-created Storage
  table and require a **one-time destination table reset** (full load / drop the existing table) after
  upgrading.
