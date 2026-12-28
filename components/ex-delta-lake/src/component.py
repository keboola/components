import glob
import io
import json
import logging
import os
import re
import sys
import tempfile
import time
from collections import OrderedDict
from contextlib import contextmanager
from functools import lru_cache
from urllib.parse import urlsplit

import databricks.sdk
import requests
from databricks.sdk import WorkspaceClient, oauth
from databricks.sdk.credentials_provider import CredentialsStrategy, OAuthCredentialsProvider, credentials_strategy
from databricks.sdk.service.catalog import TableOperation
from databricks.sdk.service.sql import (
    Disposition,
    ExecuteStatementRequestOnWaitTimeout,
    Format,
    StatementState,
)
import databricks.sdk.errors as dbx_errors
import duckdb
import polars
import pyarrow as pa
import pyarrow.parquet as pq
from duckdb.duckdb import DuckDBPyConnection
from keboola.component.base import ComponentBase, sync_action
from keboola.component.dao import SupportedDataTypes, BaseType, ColumnDefinition
from keboola.component.exceptions import UserException
from keboola.component.sync_actions import SelectElement, ValidationResult, MessageType

from configuration import Configuration, AccessMethod, DataSelectionMode, AuthType, DuckDBVersion

DUCK_DB_DIR = os.path.join(os.environ.get("TMPDIR", "/tmp"), "duckdb")
# Extensions the component needs, installed in the image by the Dockerfile: some stacks have no internet access.
BUNDLED_EXTENSION_DIR = "/opt/duckdb/extensions"

# Python of the second environment in the image (see the Dockerfile). One process can load one DuckDB, so a
# configuration that asks for the other version is run again with this interpreter.
DUCKDB_1_3_PYTHON = "/opt/duckdb-1.3/bin/python"
ENGINE_SWITCHED_ENV = "EX_DELTA_LAKE_ENGINE_SWITCHED"
# From 1.3 these words are keywords: as a bare column name in a Custom Query they are a syntax error.
# Not "at time zone" and not the "lambda x:" syntax, which are valid uses of the words.
KEYWORDS_NEW_IN_DUCKDB_1_3 = re.compile(r"\bat\b(?!\s+time\s+zone\b)|\blambda\b(?!\s+\w+\s*:)|\bunpack\b")
# The delta kernel's own wording (lowercased). The kernel lists every unknown feature in one sentence.
CATALOG_COMMITS_ERROR = re.compile(r'(?:unknown|unsupported) readerfeatures:? [^.]*"catalog(?:managed|owned)')
V2_CHECKPOINT_FEATURE_ERROR = re.compile(r'unsupported readerfeatures:? [^.]*"v2checkpoint"')
# Also the error of a damaged log of any table, so the hint for it is conditional.
CHECKPOINT_NOT_FOUND_ERROR = re.compile(r"invalid checkpoint: had a _last_checkpoint hint")
# DuckDB 1.2 puts the table path in front of the kernel's message; the path must not be searched.
KERNEL_MESSAGE_START = "with message ("

# (connect, read) timeout for Cloud Fetch presigned-link downloads, in seconds.
CLOUD_FETCH_TIMEOUT = (10, 300)

# Max seconds to poll a running Databricks statement before cancelling it.
# The preview sync action uses a short deadline to stay responsive; a full run allows longer.
STATEMENT_POLL_TIMEOUT = 1200
PREVIEW_POLL_TIMEOUT = 25

# The custom query is lowercased before the in_table placeholder is replaced.
# Not before a dot: "from in_table.col" is a column reference, not the placeholder.
IN_TABLE_PATTERN = re.compile(r"\bfrom\s+in_table\b(?!\.)")
IN_TABLE_BEFORE_SPACE_PATTERN = re.compile(r"\bfrom\s+in_table\s")
# The query defines its own CTE called in_table: "with in_table [(columns)] as [not] [materialized] (".
IN_TABLE_CTE_PATTERN = re.compile(
    r"(?:\bin_table|\"in_table\")\s*(?:\([^)]*\)\s*)?as\s*(?:not\s+)?(?:materialized\s*)?\("
)
# A string literal, a quoted identifier or a comment (left as they are), or the in_table placeholder (group 2).
IN_TABLE_OUTSIDE_QUOTES_PATTERN = re.compile(
    r"""(?<![\w$])\$(\w*)\$.*?\$\1\$"""  # dollar-quoted string, $$...$$ or $tag$...$tag$
    r"""|\be'(?:[^'\\]|\\.|'')*'"""  # escape string e'...' with backslash escapes (the query is lowercased)
    r"""|'(?:[^']|'')*'"""  # string literal
    r"""|"(?:[^"]|"")*\""""  # quoted identifier
    r"""|--[^\n]*|/\*.*?\*/"""  # comments
    r"""|(\bfrom\s+in_table\b(?!\.))""",
    re.DOTALL,
)

DATABRICKS_SDK_DIR = os.path.dirname(databricks.sdk.__file__)


def _raised_by_databricks_sdk(error: BaseException) -> bool:
    """True when the innermost frame of the error's traceback is in the Databricks SDK."""
    tb = error.__traceback__
    if tb is None:
        return False
    while tb.tb_next is not None:
        tb = tb.tb_next
    return os.path.abspath(tb.tb_frame.f_code.co_filename).startswith(DATABRICKS_SDK_DIR + os.sep)


NESTED_TYPE_IDS = ("list", "array", "map", "struct", "union")


def _running_duckdb_line() -> str:
    """'1.2' or '1.3': the release line of the DuckDB loaded in this process."""
    return ".".join(duckdb.__version__.split(".")[:2])


def _interpreter_for(requested: DuckDBVersion, running: str) -> str | None:
    """The interpreter that has the requested DuckDB, or None when this process already runs it."""
    if requested.value == running:
        return None
    if requested == DuckDBVersion.v1_3:
        return DUCKDB_1_3_PYTHON
    # 1.2 is the image's own interpreter, where every run starts; reached only outside the image.
    raise UserException(f"DuckDB {requested.value} is not available here; this environment runs DuckDB {running}.")


def _run_with_configured_duckdb():
    """Starts the component again with the interpreter of the configured DuckDB version, when it is not this one."""
    config_path = os.path.join(os.environ.get("KBC_DATADIR", "/data"), "config.json")
    try:
        with open(config_path) as f:
            requested = (json.load(f).get("parameters") or {}).get("duckdb_version")
    except (OSError, ValueError):
        return
    if requested in (None, ""):
        return
    try:
        version = DuckDBVersion(requested)
    except ValueError:
        return  # reported with the other validation errors when the configuration is loaded
    python = _interpreter_for(version, _running_duckdb_line())
    if python is None:
        return
    if os.environ.get(ENGINE_SWITCHED_ENV) or not os.path.exists(python):
        raise UserException(f"DuckDB {version.value} is not available in this image.")
    # No log line here: a sync action must print nothing but its result.
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(python, [python, "-u", *sys.argv], {**os.environ, ENGINE_SWITCHED_ENV: "1"})


def _direct_read_hint(error: BaseException) -> str | None:
    """What the user can do about a table that this DuckDB cannot read directly, or None for any other error."""
    message = str(error).lower()
    message = message[message.find(KERNEL_MESSAGE_START) + 1:] if KERNEL_MESSAGE_START in message else message
    if CATALOG_COMMITS_ERROR.search(message):
        return (
            "The table uses catalog commits (Delta feature catalogManaged), so it cannot be read directly from the"
            " storage. Use the load type 'Databricks SQL Query', or drop the feature from the table in Databricks."
        )
    if _running_duckdb_line() != DuckDBVersion.v1_2.value:
        return None
    if V2_CHECKPOINT_FEATURE_ERROR.search(message):
        return "The table has V2 checkpoints, which DuckDB 1.2 cannot read. Set 'DuckDB Version' to 1.3."
    if CHECKPOINT_NOT_FOUND_ERROR.search(message):
        return (
            "DuckDB 1.2 did not find the checkpoint of this table. If the table uses V2 checkpoints, set"
            " 'DuckDB Version' to 1.3."
        )
    return None


@lru_cache(maxsize=1)
def _keywords_not_usable_as_column() -> frozenset[str]:
    """Words that DuckDB does not read as a bare column name. TRUE, FALSE and NULL stay out: bare, they are values."""
    with duckdb.connect() as conn:
        rows = conn.execute(
            "SELECT keyword_name FROM duckdb_keywords() WHERE keyword_category IN ('reserved', 'type_function')"
        ).fetchall()
    return frozenset(r[0].lower() for r in rows) - {"true", "false", "null"}


def _column_reference(name: str) -> str:
    # Quoted only where a bare name cannot work: the list accepts typed text, so an expression must stay as it is.
    if name.strip().lower() in _keywords_not_usable_as_column():
        return '"' + name.strip().replace('"', '""') + '"'
    return name


def _text_as_duckdb_1_2(expr: str, dtype, depth: int = 0, nested: bool = False) -> str:
    """
    A SQL expression that turns a list, map, struct or union into the text DuckDB 1.2 wrote for it. From 1.3 the cast to
    text puts quotes around strings; the text is stored in output tables and can be part of a primary key.
    """
    kind = dtype.id
    if kind in ("list", "array"):
        var = f"e{depth}"
        item = _text_as_duckdb_1_2(var, dtype.children[0][1], depth + 1, True)
        joined = f"array_to_string(list_transform({expr}, lambda {var}: {item}), ', ')"
        body = f"CASE WHEN {expr} IS NULL THEN NULL ELSE '[' || COALESCE({joined}, '') || ']' END"
    elif kind == "map":
        var = f"e{depth}"
        # struct_extract, not e0.key: a dotted name would bind to a result column called e0 before the lambda's own.
        key = _text_as_duckdb_1_2(f"struct_extract({var}, 'key')", dtype.children[0][1], depth + 1, True)
        value = _text_as_duckdb_1_2(f"struct_extract({var}, 'value')", dtype.children[1][1], depth + 1, True)
        joined = f"array_to_string(list_transform(map_entries({expr}), lambda {var}: {key} || '=' || {value}), ', ')"
        body = f"CASE WHEN {expr} IS NULL THEN NULL ELSE '{{' || COALESCE({joined}, '') || '}}' END"
    elif kind == "struct":
        named = all(name for name, _ in dtype.children)
        parts = []
        for position, (name, child) in enumerate(dtype.children, start=1):
            sql_name = name.replace("'", "''")
            field = f"struct_extract({expr}, '{sql_name}')" if named else f"struct_extract({expr}, {position})"
            text = _text_as_duckdb_1_2(field, child, depth + 1, True)
            parts.append(f"'''{sql_name}'': ' || {text}" if named else text)
        opening, closing = ("{", "}") if named else ("(", ")")
        fields = " || ', ' || ".join(parts)
        body = f"CASE WHEN {expr} IS NULL THEN NULL ELSE '{opening}' || {fields} || '{closing}' END"
    elif kind == "union":
        # The text of a union is the text of the member it holds. The first child is the tag, not a member.
        members = []
        for name, child in dtype.children[1:]:
            sql_name = name.replace("'", "''")
            text = _text_as_duckdb_1_2(f"union_extract({expr}, '{sql_name}')", child, depth + 1, True)
            members.append(f"WHEN CAST(union_tag({expr}) AS VARCHAR) = '{sql_name}' THEN {text}")
        body = f"CASE WHEN {expr} IS NULL THEN NULL {' '.join(members)} END"
    else:
        body = f"CAST({expr} AS VARCHAR)"
    return f"COALESCE({body}, 'NULL')" if nested else body


class _SdkSecretsLogFilter(logging.Filter):
    """
    Keeps credentials out of the log of the Databricks SDK.

    In debug mode the SDK logs every API request and answer as JSON with strings cut at 96 characters. That showed
    the temporary storage credentials of a table (short values whole, of a long one the start) and the path of a
    Cloud Fetch link. The SDK's debug records are therefore dropped as a whole: what is not logged cannot leak, in
    whatever shape the SDK writes it. A record counts as the SDK's by the name of its logger (`databricks.*`) or by
    the file that logged it (inside the installed `databricks` package), so a renamed logger changes nothing.

    The SDK's records of info level and above stay. In them the credential values are replaced, a link is cut down to
    scheme, host and port, and the headers that come with a link are replaced as a whole; only the JSON shape
    `"key": "value"` is recognised there. Other records pass untouched.
    """

    REDACTED = "**REDACTED**"
    UNREADABLE = "A Databricks SDK log message could not be checked for credentials and was left out."
    # Every string field of the SDK's temporary credential classes, and the token fields of an OAuth answer.
    SECRET_KEYS = (
        "aad_token",
        "access_key_id",
        "access_point",
        "access_token",
        "client_secret",
        "id_token",
        "oauth_token",
        "refresh_token",
        "sas_token",
        "secret_access_key",
        "session_token",
    )
    # A JSON string; a value the SDK cut in a body that is not JSON has no closing quote.
    _SECRET = re.compile(r'("(?:%s)"\s*:\s*)"(?:[^"\\]|\\.)*(?:"|\Z)' % "|".join(SECRET_KEYS))
    _LINK = re.compile(
        r'("external_link"\s*:\s*")(?:([a-zA-Z][a-zA-Z0-9+.-]*://)(?:[^"/?#\\@]*@)*([^"/?#\\@]*))?(?:[^"\\]|\\.)*'
    )
    _HEADERS = re.compile(r'"http_headers"\s*:\s*(?=[{\[])')
    _AUTH_HEADER = re.compile(r"(?im)^(> \* (?:proxy-)?authorization:\s*).*$")
    _MARKERS = SECRET_KEYS + ("external_link", "http_headers", "uthorization:")
    # The directory of the `databricks` packages (the SDK lives in its `sdk` folder), with a trailing separator.
    _PACKAGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(databricks.sdk.__file__))), "")

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._is_from_databricks(record):
            return True
        if record.levelno < logging.INFO:
            return False
        try:
            message = record.getMessage()
            if record.exc_info and not record.exc_text:
                record.exc_text = logging.Formatter().formatException(record.exc_info)
            if record.exc_text:
                record.exc_text = self._redact(record.exc_text)
            if not any(marker in message for marker in self._MARKERS):
                return True
            message = self._redact(message)
        except Exception:
            # Never let a log message fail the job, and never pass a message on that was not checked.
            message = self.UNREADABLE
            record.exc_info = record.exc_text = None
        record.msg = message
        record.args = None
        return True

    @classmethod
    def _is_from_databricks(cls, record: logging.LogRecord) -> bool:
        """By the logger's name, or by the file that logged it, which does not depend on how the SDK names loggers."""
        if record.name == "databricks" or record.name.startswith("databricks."):
            return True
        try:
            return os.path.abspath(record.pathname).startswith(cls._PACKAGE_DIR)
        except (AttributeError, TypeError, ValueError):
            return False

    def _redact(self, message: str) -> str:
        if not any(marker in message for marker in self._MARKERS):
            return message
        message = self._redact_headers(message)
        message = self._SECRET.sub(lambda m: f'{m.group(1)}"{self.REDACTED}"', message)
        message = self._LINK.sub(lambda m: f"{m.group(1)}{m.group(2) or ''}{m.group(3) or ''}/{self.REDACTED}", message)
        return self._AUTH_HEADER.sub(lambda m: m.group(1) + self.REDACTED, message)

    def _redact_headers(self, message: str) -> str:
        """Replaces the whole value of every `http_headers` key; one that is not closed goes up to the end."""
        parts = []
        position = 0
        while match := self._HEADERS.search(message, position):
            end = self._end_of_json_value(message, match.end())
            parts += [message[position:match.end()], f'"{self.REDACTED}"']
            position = end
        return "".join(parts) + message[position:]

    @staticmethod
    def _end_of_json_value(text: str, start: int) -> int:
        depth = 0
        in_string = False
        index = start
        while index < len(text):
            char = text[index]
            if in_string:
                if char == "\\":
                    index += 1
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char in "{[":
                depth += 1
            elif char in "}]":
                depth -= 1
                if depth == 0:
                    return index + 1
            index += 1
        return len(text)

    @classmethod
    def install(cls):
        """
        Puts the filter on the SDK's logger and on every handler of the root logger.

        A filter of a logger sees only the records logged on that very logger, so the handlers are covered too:
        they get the records of every logger, and only there a record of the SDK under another logger name can be
        told by its source file. A handler added to the root logger later is not covered. No log level is changed:
        a sync action mutes the root logger, and a level set on the SDK's logger would let its records through.
        """
        for target in (logging.getLogger("databricks.sdk"), *logging.getLogger().handlers):
            if not any(isinstance(f, cls) for f in target.filters):
                target.addFilter(cls())


class Component(ComponentBase):
    def __init__(self):
        super().__init__()
        self.params = Configuration(**self.configuration.parameters)
        if self.params.duckdb_version.value != _running_duckdb_line():
            # The start-up switch did not happen: never run silently on another version than the configured one.
            raise UserException(
                f"The configuration asks for DuckDB {self.params.duckdb_version.value}, but DuckDB"
                f" {duckdb.__version__} is running."
            )
        self._connection = None
        self._workspace_result_glob = None
        self.source_uri = self.build_source_uri()

    def run(self):
        logging.info("Using DuckDB %s.", duckdb.__version__)
        with self._databricks_errors():
            if self.params.data_selection.mode == DataSelectionMode.workspace_query:
                self._workspace_result_glob = self._execute_workspace_query(self.params.data_selection.query)

            self._connection = self.init_connection()
        table_name = self.get_table_name()
        query = self.get_query()

        with self._custom_query_errors(), self._direct_read_errors():
            self._export(query, table_name)
        self._connection.close()

    def _export(self, query: str, table_name: str):
        if self.params.destination.parquet_output:
            out_file = self.create_out_file_definition(f"{table_name}.parquet")
            q = f" COPY ({query}) TO '{out_file.full_path}'; "
            logging.debug(f"Running query: {q}; ")
            start = time.time()
            self._connection.execute(q)
            logging.debug(f"Query finished successfully in {time.time() - start} seconds")
            self.write_manifest(out_file)
        else:
            table_meta = self._connection.execute(f"""DESCRIBE {query};""").fetchall()
            schema = OrderedDict(
                {c[0]: ColumnDefinition(data_types=self.to_base_type(c[1])) for c in table_meta}
            )

            out_table = self.create_out_table_definition(
                f"{table_name}.csv",
                schema=schema,
                primary_key=self.params.destination.primary_key,
                incremental=self.params.destination.incremental,
                has_header=True,
            )

            try:
                # The types are known from DESCRIBE: a query without nested columns is not planned once more.
                has_nested = any(self._is_complex_duckdb_type(c[1].strip().upper()) for c in table_meta)
                # DuckDB 1.2 writes that text itself; from 1.3 the query has to rebuild it.
                convert = has_nested and _running_duckdb_line() != DuckDBVersion.v1_2.value
                csv_query = self._with_nested_columns_as_duckdb_1_2_text(query) if convert else query
                q = f"COPY ({csv_query}) TO '{out_table.full_path}' (HEADER, DELIMITER ',', FORCE_QUOTE *)"
                logging.debug(f"Running query: {q}; ")
                start = time.time()
                self._connection.execute(q)
                logging.debug(f"Query finished successfully in {time.time() - start} seconds")
            except duckdb.duckdb.ConversionException as e:
                raise UserException(f"Error during query execution: {e}")

            self.write_manifest(out_table)

    @contextmanager
    def _custom_query_errors(self):
        """Reports an invalid custom query as a user error, with a hint when it does not use in_table."""
        try:
            yield
        except (duckdb.BinderException, duckdb.CatalogException, duckdb.ParserException) as e:
            if self.params.data_selection.mode != DataSelectionMode.custom_query:
                raise
            message = f"The custom query failed: {e}"
            if (
                isinstance(e, duckdb.ParserException)
                and _running_duckdb_line() != DuckDBVersion.v1_2.value
                and KEYWORDS_NEW_IN_DUCKDB_1_3.search(self.params.data_selection.query.lower())
            ):
                message += (
                    ' Note: in DuckDB 1.3 the words at, lambda and unpack are keywords. If one of them is a column'
                    ' name in the query, write it in double quotes, e.g. "at".'
                )
            if not IN_TABLE_PATTERN.search(self.params.data_selection.query.lower()):
                message += (
                    " In 'Custom Query' mode, reference the selected source table as in_table,"
                    " e.g. SELECT * FROM in_table. To query tables by their full catalog.schema.table name,"
                    " use the 'Databricks SQL Query' load type."
                )
            raise UserException(message) from e

    @staticmethod
    @contextmanager
    def _direct_read_errors():
        """Reports a table that this DuckDB cannot read directly as a user error that says what to do."""
        try:
            yield
        except duckdb.IOException as e:
            hint = _direct_read_hint(e)
            if hint is None:
                raise
            raise UserException(f"{hint} DuckDB reported: {e}") from e

    @staticmethod
    @contextmanager
    def _databricks_errors():
        """Reports Databricks API and authentication failures as user errors with the Databricks message."""
        try:
            yield
        except dbx_errors.platform.DatabricksError as e:
            raise UserException(f"Databricks request failed: {e}") from e
        except ValueError as e:
            # The SDK raises authentication failures (e.g. invalid_client) as a plain ValueError.
            if not _raised_by_databricks_sdk(e):
                raise
            raise UserException(f"Databricks authentication failed: {e}") from e

    def init_connection(self, needs_source: bool = False) -> DuckDBPyConnection:
        """
        Returns connection to temporary DuckDB database.
        With needs_source=True it can read the source table even in workspace_query mode (table preview).
        """
        os.makedirs(DUCK_DB_DIR, exist_ok=True)
        # TODO: On GCP consider changin tmp to /opt/tmp
        config = dict(
            temp_directory=DUCK_DB_DIR,
            extension_directory=os.path.join(DUCK_DB_DIR, "extensions"),
            threads=self.params.threads,
            max_memory=f"{self.params.max_memory}MB",
        )
        conn = duckdb.connect(config=config)
        # Loaded before any query, so DuckDB does not download them. Other extensions (a function in a Custom
        # Query) still autoinstall into extension_directory, as before.
        # The image holds the extensions of both DuckDB versions; DuckDB keeps each version in its own folder.
        own_extensions = os.path.join(BUNDLED_EXTENSION_DIR, f"v{duckdb.__version__}", "**", "*.duckdb_extension")
        for path in sorted(glob.glob(own_extensions, recursive=True)):
            conn.execute(f"LOAD '{path}'")

        # In workspace_query mode the query is executed on the Databricks warehouse and only the staged
        # result parquet is read locally, so no cloud storage secret is needed.
        if needs_source or self.params.data_selection.mode != DataSelectionMode.workspace_query:
            conn.execute(self.build_connection_query())

        if not self.params.destination.preserve_insertion_order:
            conn.execute("SET preserve_insertion_order = false;").fetchall()

        return conn

    def _get_workspace_client(self) -> WorkspaceClient:
        """
        Returns a Databricks WorkspaceClient authenticated either with a personal access token (PAT)
        or with service principal (OAuth M2M) credentials, depending on the selected auth type.
        """
        _SdkSecretsLogFilter.install()
        host = self.params.unity_catalog_url
        # The SDK adds https:// to a host without a scheme; without it urlsplit finds no port.
        with_scheme = host if not host or "://" in host else f"https://{host}"
        try:
            port = urlsplit(with_scheme).port if with_scheme else None
        except ValueError:
            raise UserException(f"Invalid port in the Unity Catalog URL: {host}")

        if self.params.auth_type == AuthType.service_principal:
            extra = {}
            if port:
                extra["credentials_strategy"] = self._oauth_m2m_on_host(with_scheme)
            return WorkspaceClient(
                host=host,
                client_id=self.params.unity_catalog_client_id,
                client_secret=self.params.unity_catalog_client_secret,
                **extra,
            )
        return WorkspaceClient(host=host, token=self.params.unity_catalog_token)

    @staticmethod
    def _oauth_m2m_on_host(host: str) -> CredentialsStrategy:
        """
        OAuth M2M with the token endpoint on the configured host, port included.
        The SDK takes the OIDC endpoints from the workspace metadata, which names the host without the port,
        so behind a gateway on a non-default port the token request times out after 5 minutes.
        """
        token_url = f"{host.rstrip('/')}/oidc/v1/token"

        @credentials_strategy("oauth-m2m", ["host", "client_id", "client_secret"])
        def strategy(cfg) -> OAuthCredentialsProvider:
            token_source = oauth.ClientCredentials(
                client_id=cfg.client_id,
                client_secret=cfg.client_secret,
                token_url=token_url,
                scopes=cfg.get_scopes_as_string(),
                use_header=True,
            )

            def headers() -> dict[str, str]:
                token = token_source.token()
                return {"Authorization": f"{token.token_type} {token.access_token}"}

            return OAuthCredentialsProvider(headers, token_source.token)

        return strategy

    def _execute_workspace_query(
        self, query: str, row_limit: int = None, poll_timeout: int = STATEMENT_POLL_TIMEOUT
    ) -> str:
        """
        Executes a SQL query on a Databricks SQL warehouse (Statement Execution API) and stages the
        result locally as parquet files using Cloud Fetch (EXTERNAL_LINKS + ARROW_STREAM).

        Returns a glob path of the staged parquet files, suitable for DuckDB `read_parquet`.
        """
        warehouse_id = self.params.data_selection.warehouse_id
        if not warehouse_id:
            raise UserException("A SQL Warehouse must be selected to run a Databricks SQL query.")
        if not query:
            raise UserException("The query must not be empty.")

        w = self._get_workspace_client()

        # A short limit (a sync action) counts from the submission and the first wait fits in it (Databricks
        # accepts 5-50 s), so the action stays inside its own time limit. A long limit (a job) counts from the
        # end of the first wait, as before.
        first_wait = max(5, min(30, int(poll_timeout)))
        submitted = time.time()
        try:
            resp = w.statement_execution.execute_statement(
                warehouse_id=warehouse_id,
                statement=query,
                disposition=Disposition.EXTERNAL_LINKS,
                format=Format.ARROW_STREAM,
                wait_timeout=f"{first_wait}s",
                on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CONTINUE,
                row_limit=row_limit,
            )

            statement_id = resp.statement_id
            deadline = (submitted if poll_timeout < 30 else time.time()) + poll_timeout
            while resp.status and resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
                if time.time() > deadline:
                    # Cancel so a hung/cold warehouse stops billing instead of running to the job timeout.
                    self._cancel_statement(w, statement_id)
                    raise UserException(
                        f"Databricks query did not finish within {poll_timeout}s and was cancelled. "
                        "Try a larger warehouse or a simpler query."
                    )
                time.sleep(2)
                resp = w.statement_execution.get_statement(statement_id)

            if not resp.status or resp.status.state != StatementState.SUCCEEDED:
                error = resp.status.error.message if resp.status and resp.status.error else "unknown error"
                raise UserException(f"Databricks query failed: {error}")
        except dbx_errors.platform.DatabricksError as e:
            raise UserException(f"Databricks query failed: {str(e)}") from e

        result_dir = os.path.join(DUCK_DB_DIR, "dbx_result")
        os.makedirs(result_dir, exist_ok=True)

        # In debug mode urllib3 would log the request line of every download: the path and the presigned signature.
        logging.getLogger("urllib3.connectionpool").setLevel(logging.INFO)

        chunk_index = 0
        result = resp.result
        try:
            while result is not None:
                for link in result.external_links or []:
                    # Presigned URL - fetched WITHOUT an Authorization header, but any headers the link
                    # requires (e.g. Azure blob headers) must be forwarded as-is.
                    r = requests.get(
                        link.external_link, headers=link.http_headers or {}, timeout=CLOUD_FETCH_TIMEOUT
                    )
                    r.raise_for_status()
                    table = pa.ipc.open_stream(io.BytesIO(r.content)).read_all()
                    pq.write_table(table, os.path.join(result_dir, f"chunk_{chunk_index}.parquet"))
                    chunk_index += 1

                next_index = result.next_chunk_index
                if next_index is None:
                    break
                result = w.statement_execution.get_statement_result_chunk_n(statement_id, next_index)
        except requests.RequestException as e:
            # Never surface str(e): for an HTTP error it embeds the presigned URL incl. the Azure SAS
            # signature. Suppress the cause too (`from None`) so it can't leak via the logged traceback.
            detail = type(e).__name__
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status is not None:
                detail = f"{detail} (HTTP {status})"
            raise UserException(f"Failed to download query result from Databricks ({detail}).") from None
        except dbx_errors.platform.DatabricksError as e:
            raise UserException(f"Failed to fetch query result from Databricks: {str(e)}") from e

        if chunk_index == 0:
            # Empty result: build an empty parquet from the result schema so the output table still has
            # the correct columns and types and an (empty) manifest is written downstream.
            columns = resp.manifest.schema.columns if resp.manifest and resp.manifest.schema else []
            # A list, not a dict: duplicate names (a join without aliases) must stay, as in a non-empty result.
            empty = pa.table(
                [pa.array([], type=self._arrow_type_from_column(c)) for c in columns], names=[c.name for c in columns]
            )
            pq.write_table(empty, os.path.join(result_dir, "chunk_0.parquet"))

        return os.path.join(result_dir, "*.parquet")

    @staticmethod
    def _cancel_statement(w: WorkspaceClient, statement_id: str):
        try:
            w.statement_execution.cancel_execution(statement_id)
        except dbx_errors.platform.DatabricksError:
            logging.warning("Failed to cancel Databricks statement %s", statement_id)

    @staticmethod
    def _arrow_type_from_column(column) -> "pa.DataType":
        """Maps a Databricks result-manifest column to a pyarrow type (used for empty results)."""
        type_name = column.type_name.value if column.type_name else "STRING"
        if type_name == "DECIMAL":
            return pa.decimal128(column.type_precision or 38, column.type_scale or 0)
        return {
            "BOOLEAN": pa.bool_(),
            "BYTE": pa.int8(),
            "SHORT": pa.int16(),
            "INT": pa.int32(),
            "LONG": pa.int64(),
            "FLOAT": pa.float32(),
            "DOUBLE": pa.float64(),
            "DATE": pa.date32(),
            "TIMESTAMP": pa.timestamp("us"),
        }.get(type_name, pa.string())

    def _get_temp_credentials(self, w: WorkspaceClient):
        src = self.params.source
        full_name = f"{src.catalog}.{src.schema_name}.{src.table}"
        try:
            table_id = w.tables.get(full_name=full_name).table_id
        except dbx_errors.platform.PermissionDenied as e:
            raise UserException(f"Permission denied: {str(e)}")

        try:
            return w.temporary_table_credentials.generate_temporary_table_credentials(
                operation=TableOperation.READ, table_id=table_id
            )
        except dbx_errors.platform.PermissionDenied as e:
            raise UserException(
                f"Permission denied: {str(e)} Reading table {full_name} directly from storage needs the"
                " EXTERNAL USE SCHEMA privilege on its schema."
            )
        except (dbx_errors.platform.BadRequest, dbx_errors.platform.NotImplemented) as e:
            # Only a rejected request means the table type is not supported; other errors (for example a
            # temporary outage) keep the plain Databricks message.
            raise UserException(
                f"Unity Catalog could not issue temporary credentials to read table {full_name}: {e}"
                " Unity Catalog issues them only for managed and external Delta tables. Tables shared through"
                " Delta Sharing or Databricks Marketplace, views, and tables with row filters or column masks"
                " are not supported. To read such a table, use the 'Databricks SQL Query' load type."
            ) from e

    def build_connection_query(self):
        session_token = None
        blob_endpoint = None
        if self.params.access_method == AccessMethod.unity_catalog:
            w = self._get_workspace_client()

            temp_creds = self._get_temp_credentials(w)
            if temp_creds.aws_temp_credentials:
                credential_type = "aws_temp_credentials"
            elif temp_creds.azure_user_delegation_sas:
                credential_type = "azure_user_delegation_sas"
            else:
                credential_type = "none"
            # The URL itself carries no signature (the SAS is a separate field), so it is safe to log.
            logging.debug(
                "Unity Catalog temporary credentials: url='%s', credential_type=%s, expiration_time=%s",
                temp_creds.url,
                credential_type,
                getattr(temp_creds, "expiration_time", None),
            )
            self.source_uri = temp_creds.url

            if temp_creds.aws_temp_credentials:
                self.params.provider = "s3"
                self.params.aws_region = w.metastores.summary().region
                self.params.aws_key_id = temp_creds.aws_temp_credentials.access_key_id
                self.params.aws_key_secret = temp_creds.aws_temp_credentials.secret_access_key
                session_token = temp_creds.aws_temp_credentials.session_token

            elif temp_creds.azure_user_delegation_sas:
                self.params.provider = "abs"
                # url always has this pattern: ...@ACCOUNT_NAME.dfs... https://docs.databricks.com/aws/en/connect/storage/azure-storage?language=Account%C2%A0key#access-azure-storage  # noqa: E501
                self.params.abs_account_name, blob_endpoint, self.source_uri = self._abfss_to_blob(
                    temp_creds.url, self.params.abs_port
                )
                self.params.abs_sas_token = temp_creds.azure_user_delegation_sas.sas_token
                logging.debug(
                    "Extracted storage account name '%s' from the credentials URL; "
                    "user delegation SAS received (%s chars, value not logged).",
                    self.params.abs_account_name,
                    len(self.params.abs_sas_token or ""),
                )
                logging.debug("Source URI used for delta_scan: '%s'", self.source_uri)

            else:
                raise UserException(
                    "Unsupported provider for Unity Catalog: only Azure Blob Storage and AWS S3 are supported."
                )

        match self.params.provider:
            case "abs":
                abs_conn_str = (
                    f"AccountName={self.params.abs_account_name};SharedAccessSignature={self.params.abs_sas_token}"
                )
                if not blob_endpoint and self.params.abs_port:
                    # Direct storage: az:// URIs carry no host, so the port can only be passed
                    # through an explicit endpoint in the connection string.
                    blob_endpoint = (
                        f"https://{self.params.abs_account_name}.blob.core.windows.net:{self.params.abs_port}"
                    )
                if blob_endpoint:
                    # Pins host and port for both readers of a delta_scan: the C++ azure extension
                    # (straight from BlobEndpoint) and delta's Rust object_store (duckdb-delta forwards
                    # BlobEndpoint on as its azure_endpoint option).
                    abs_conn_str += f";BlobEndpoint={blob_endpoint}"
                    logging.debug("Azure secret uses an explicit BlobEndpoint '%s'.", blob_endpoint)
                query = f"""
                        CREATE SECRET (
                            TYPE AZURE,
                            CONNECTION_STRING '{abs_conn_str}');
                        SET azure_transport_option_type = 'curl';
                        """
            case "s3":
                query = f"""
                        CREATE SECRET (
                            TYPE S3,
                            REGION '{self.params.aws_region}',
                            KEY_ID '{self.params.aws_key_id}',
                            SECRET '{self.params.aws_key_secret}' %s
                            );
                       """ % (f",SESSION_TOKEN '{session_token}'" if session_token else "")
            case "gcs":
                query = f"""
                        CREATE SECRET (
                            TYPE GCS,
                            KEY_ID '{self.params.gcp_hmac_id}',
                            SECRET '{self.params.gcp_hmac_secret}'
                            );
                       """
            case _:
                raise UserException(f"Unknown provider: {self.params.provider}")

        return query

    @staticmethod
    def _abfss_to_blob(url: str, fallback_port: int | None = None) -> tuple[str, str | None, str]:
        """
        Re-addresses a Unity Catalog storage URL onto the Blob endpoint when a non-default port is in effect.

        Unity Catalog hands out `abfss://<container>@<account>.dfs.<suffix>[:<port>]/<path>`, but that
        DFS route cannot honour a non-standard port. The Azure SDK for C++ builds its DataLake service
        URL from the connection string's `DfsEndpoint` key alone and otherwise rebuilds it from
        `AccountName`, so neither the port in the URL nor a `BlobEndpoint` pinning host:port reaches
        the reader, and it falls back to 443 (duckdb/duckdb-azure#77). Addressing the same data as
        `az://<container>/<path>` with an explicit `BlobEndpoint` keeps the port, and is the
        combination duckdb-azure and duckdb-delta test against Azurite (itself on a non-default port).

        The port is taken from the credentials URL when Databricks states one; otherwise
        `fallback_port` (the configured `abs_port`) is applied, because a private-endpoint workspace
        can hand out a portless URL even when the storage endpoint is not on 443. Without any port the
        URL is returned unchanged and no endpoint is pinned, so default-port accounts read exactly as before.

        Returns (account_name, blob_endpoint or None, duckdb_uri).
        """
        parts = urlsplit(url)
        try:
            container, host, port = parts.username, parts.hostname, parts.port
        except ValueError:
            # An unparseable port makes .port raise rather than return None.
            raise UserException(f"Unable to parse the storage URL returned by Unity Catalog: {url}")

        if not container or not host or "." not in host:
            raise UserException(
                "Unexpected storage URL returned by Unity Catalog, expected "
                f"abfss://<container>@<account>.dfs.<suffix>/<path>: {url}"
            )

        if port and fallback_port and fallback_port != port:
            logging.debug(
                "Configured storage port %s overridden by port %s stated in the credentials URL.",
                fallback_port,
                port,
            )
        port = port or fallback_port

        account = host.split(".", 1)[0]
        if not port:
            return account, None, url

        # The DFS and Blob endpoints of an account differ only in this label.
        blob_endpoint = f"https://{host.replace('.dfs.', '.blob.', 1)}:{port}"
        return account, blob_endpoint, f"az://{container}/{parts.path.lstrip('/')}"

    def build_source_uri(self):
        match self.params.provider:
            case "abs":
                source_uri = f"az://{self.params.source.container_name}/{self.params.source.blob_name}"
            case "s3":
                source_uri = f"s3://{self.params.source.container_name}/{self.params.source.blob_name}"
            case "gcs":
                source_uri = f"gs://{self.params.source.container_name}/{self.params.source.blob_name}"
            case _:
                source_uri = None

        return source_uri

    def get_table_name(self):
        if not (self.params.destination.table_name or self.params.destination.file_name):
            parts = [
                self.params.source.container_name,
                self.params.source.blob_name,
                self.params.source.catalog,
                self.params.source.schema_name,
                self.params.source.table,
            ]
            table_name = "-".join(filter(None, parts))
        else:
            table_name = self.params.destination.table_name or self.params.destination.file_name
        # workspace_query has no source table to derive a name from; fall back to a generic name.
        return table_name or "query_result"

    def _with_nested_columns_as_duckdb_1_2_text(self, query: str) -> str:
        result = self._connection.sql(query)
        if not any(t.id in NESTED_TYPE_IDS for t in result.types):
            return query
        # By position (#n): a query can return two columns of the same name.
        columns = []
        for position, (name, dtype) in enumerate(zip(result.columns, result.types), start=1):
            if dtype.id in NESTED_TYPE_IDS:
                alias = name.replace('"', '""')
                columns.append(f'{_text_as_duckdb_1_2(f"#{position}", dtype)} AS "{alias}"')
            else:
                columns.append(f"#{position}")
        return f"SELECT {', '.join(columns)} FROM ({query})"

    def get_query(self):
        mode = self.params.data_selection.mode
        if mode == DataSelectionMode.workspace_query:
            # The user's SQL already ran on the warehouse; here we only read the staged result.
            query = f"SELECT * FROM read_parquet('{self._workspace_result_glob}')"
        elif mode == DataSelectionMode.custom_query:
            query = self._resolve_in_table(self.params.data_selection.query)
        elif mode == DataSelectionMode.select_columns:
            query = f"""
            SELECT {", ".join(_column_reference(c) for c in self.params.data_selection.columns)}
            FROM delta_scan('{self.source_uri}')"""
        elif mode == DataSelectionMode.all_data:
            query = f"SELECT * FROM delta_scan('{self.source_uri}')"
        else:
            raise UserException("Invalid data selection mode")

        return query

    def _resolve_in_table(self, query: str) -> str:
        # A function as the replacement: a backslash in the source URI must not be read as a regex escape.
        scan = f"FROM delta_scan('{self.source_uri}')"
        resolved, found = query.lower(), False
        # Comments and literals blanked; the quoted name "in_table" stays, it can declare the CTE.
        sql_only = IN_TABLE_OUTSIDE_QUOTES_PATTERN.sub(
            lambda m: m.group(0) if m.group(2) or m.group(0) == '"in_table"' else " ", resolved
        )
        if IN_TABLE_CTE_PATTERN.search(sql_only):
            # A reference without a space after it is the query's own CTE; 0.1.1 replaced only "from in_table ".
            return resolved.replace("from in_table ", f"{scan} ")

        def replace(match: re.Match) -> str:
            nonlocal found
            if not match.group(2):
                return match.group(0)
            found = True
            return scan

        resolved = IN_TABLE_OUTSIDE_QUOTES_PATTERN.sub(replace, resolved)
        if found or not IN_TABLE_BEFORE_SPACE_PATTERN.search(resolved):
            return resolved
        # No placeholder outside quotes, but one that 0.1.1 replaced (whitespace follows it): the query uses
        # a quoting this pattern does not know, so replace every occurrence, as before.
        return IN_TABLE_PATTERN.sub(lambda _: scan, resolved)

    @staticmethod
    def _is_complex_duckdb_type(normalized_dtype: str) -> bool:
        """
        True for DuckDB nested/complex types that have no scalar Keboola equivalent:
        arrays/lists (end with "[]", e.g. `INTEGER[]`, `DECIMAL(10,2)[]`) and STRUCT/MAP/LIST/UNION.
        """
        return normalized_dtype.endswith("]") or normalized_dtype.split("(")[0].strip() in (
            "STRUCT",
            "MAP",
            "LIST",
            "UNION",
        )

    @staticmethod
    def to_base_type(dtype: str) -> BaseType:
        """
        Converts a DuckDB DESCRIBE type string (e.g. "DECIMAL(10,0)", "VARCHAR(255)") into a Keboola
        BaseType, preserving the precision/scale or length only for genuine scalar types. Complex
        types (arrays/struct/map) map to STRING with no length.
        """
        base_type = Component.convert_base_types(dtype)
        normalized = dtype.strip().upper()
        base_name = normalized.split("(")[0].strip()
        length = None
        if not Component._is_complex_duckdb_type(normalized) and "(" in dtype:
            if base_type == SupportedDataTypes.NUMERIC or base_name in ("VARCHAR", "CHAR", "BPCHAR"):
                length = dtype[dtype.index("(") + 1:dtype.rindex(")")].replace(" ", "")
        return BaseType(dtype=base_type, length=length)

    @staticmethod
    def convert_base_types(dtype: str) -> SupportedDataTypes:
        normalized = dtype.strip().upper()
        # Nested/complex types (arrays, STRUCT/MAP/LIST/UNION) are serialized as text -> STRING.
        if Component._is_complex_duckdb_type(normalized):
            return SupportedDataTypes.STRING
        # DuckDB DESCRIBE returns parametrized types (e.g. "DECIMAL(10,0)"); strip the precision/scale
        # suffix so the base type matches.
        base_type = normalized.split("(")[0].strip()
        if base_type in [
            "TINYINT",
            "SMALLINT",
            "INTEGER",
            "BIGINT",
            "HUGEINT",
            "UTINYINT",
            "USMALLINT",
            "UINTEGER",
            "UBIGINT",
            "UHUGEINT",
        ]:
            return SupportedDataTypes.INTEGER
        elif base_type in ["DECIMAL", "NUMERIC"]:
            return SupportedDataTypes.NUMERIC
        elif base_type in ["REAL", "FLOAT", "DOUBLE"]:
            return SupportedDataTypes.FLOAT
        elif base_type == "BOOLEAN":
            return SupportedDataTypes.BOOLEAN
        elif base_type in ["TIMESTAMP", "TIMESTAMP WITH TIME ZONE"]:
            return SupportedDataTypes.TIMESTAMP
        elif base_type == "DATE":
            return SupportedDataTypes.DATE
        else:
            return SupportedDataTypes.STRING

    def _exported_column_names(self, names: list[str]) -> list[str]:
        """
        The names these query result columns get in the output. The result is staged as parquet and read by
        DuckDB, which renames duplicate names (case-insensitive: id, id, ID -> id, id_1, ID_2); the same writer
        and reader give the same names here.
        """
        if not names:
            return []
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "columns.parquet")
            pq.write_table(pa.table([pa.array([], pa.string())] * len(names), names=names), path)
            return [c[0] for c in self._connection.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()]

    @sync_action("list_columns")
    def list_columns(self):
        if self.params.data_selection.mode == DataSelectionMode.workspace_query:
            # The output (and so the primary key) has the columns of the query result, not of the source table.
            # DESCRIBE QUERY returns them (col_name, data_type) without running the query.
            query = (self.params.data_selection.query or "").strip().rstrip(";").strip()
            if not query:
                raise UserException("The query must not be empty.")
            result_glob = self._execute_workspace_query(f"DESCRIBE QUERY {query}", poll_timeout=PREVIEW_POLL_TIMEOUT)
            self._connection = self.init_connection()
            out = self._connection.execute(f"SELECT col_name, data_type FROM read_parquet('{result_glob}')").fetchall()
            names = self._exported_column_names([c[0] for c in out])
            out = [(name, c[1]) for name, c in zip(names, out)]
        else:
            self._connection = self.init_connection(needs_source=True)
            with self._direct_read_errors():
                out = self._connection.execute(f"""
                DESCRIBE
                FROM delta_scan('{self.source_uri}');
                """).fetchall()

        column_names = [SelectElement(c[0], f"{c[0]} ({c[1]})") for c in out]

        return column_names

    @sync_action("table_preview")
    def table_preview(self):
        self._connection = self.init_connection(needs_source=True)

        with self._direct_read_errors():
            out = self._connection.execute(f"""
                    SELECT *
                    FROM delta_scan('{self.source_uri}')
                    LIMIT 10;
                    """).pl()

        formatted_output = self.to_markdown(out)

        return ValidationResult(formatted_output, MessageType.SUCCESS)

    def to_markdown(self, out):
        polars.Config.set_tbl_formatting("ASCII_MARKDOWN")
        polars.Config.set_tbl_hide_dataframe_shape(True)
        formatted_output = str(out)
        return formatted_output

    @sync_action("query_preview")
    def query_preview(self):
        self._connection = self.init_connection()

        query = self._resolve_in_table(self.params.data_selection.query)

        if "limit" not in query.lower():
            query = f"{query} LIMIT 10;"

        with self._custom_query_errors(), self._direct_read_errors():
            out = self._connection.execute(query).pl()

        formatted_output = self.to_markdown(out)

        return ValidationResult(formatted_output, MessageType.SUCCESS)

    @sync_action("list_uc_catalogs")
    def list_uc_catalogs(self):
        w = self._get_workspace_client()
        catalogs = w.catalogs.list()
        return [SelectElement(c.name) for c in catalogs]

    @sync_action("list_uc_schemas")
    def list_uc_schemas(self):
        w = self._get_workspace_client()
        schemas = w.schemas.list(self.params.source.catalog)
        return [SelectElement(s.name) for s in schemas]

    @sync_action("list_uc_tables")
    def list_uc_tables(self):
        w = self._get_workspace_client()
        tables = w.tables.list(self.params.source.catalog, self.params.source.schema_name)
        return [SelectElement(t.name) for t in tables]

    @sync_action("list_warehouses")
    def list_warehouses(self):
        w = self._get_workspace_client()
        return [SelectElement(wh.id, wh.name) for wh in w.warehouses.list()]

    @sync_action("workspace_query_preview")
    def workspace_query_preview(self):
        result_glob = self._execute_workspace_query(
            self.params.data_selection.query, row_limit=10, poll_timeout=PREVIEW_POLL_TIMEOUT
        )
        self._connection = self.init_connection()
        out = self._connection.execute(f"SELECT * FROM read_parquet('{result_glob}')").pl()
        return ValidationResult(self.to_markdown(out), MessageType.SUCCESS)


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        _run_with_configured_duckdb()
        comp = Component()
        # this triggers the run method by default and is controlled by the configuration.action parameter
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
