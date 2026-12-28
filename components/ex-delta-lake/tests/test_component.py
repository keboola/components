import json
import logging
import sys
import unittest
import mock
import os
import tempfile
from types import SimpleNamespace as NS

from freezegun import freeze_time

import databricks.sdk.errors as dbx_errors
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import requests
from databricks.sdk.logger.round_trip_logger import RoundTrip
from databricks.sdk.service.sql import StatementState
from keboola.component.dao import SupportedDataTypes
from keboola.component.exceptions import UserException

import component
from component import Component, _SdkSecretsLogFilter
from configuration import Configuration, DuckDBVersion

# The image runs these tests once per DuckDB version (see scripts/build_n_test.sh).
ON_DUCKDB_1_2 = component._running_duckdb_line() == "1.2"


def make_component(**param_overrides):
    """Build a Component instance without running ComponentBase.__init__ (no datadir needed)."""
    params = {
        "access_method": "unity_catalog",
        "unity_catalog_url": "https://workspace.example.com",
        "source": {},
        "data_selection": {},
        "destination": {},
    }
    params.update(param_overrides)
    comp = Component.__new__(Component)
    comp.params = Configuration(**params)
    comp._workspace_result_glob = None
    comp.source_uri = None
    return comp


def fake_response(state, external_links=None, next_chunk_index=None, columns=None, error=None):
    status = NS(state=state, error=(NS(message=error) if error else None))
    result = None
    if external_links is not None:
        result = NS(external_links=external_links, next_chunk_index=next_chunk_index)
    manifest = NS(schema=NS(columns=columns or []))
    return NS(statement_id="stmt-1", status=status, result=result, manifest=manifest)


def fake_link(url="https://presigned/chunk", headers=None):
    return NS(external_link=url, http_headers=headers)


CLOUD_FETCH_URL_1 = "https://acct.blob.core.windows.net/results/chunk-1?sv=2021&sig=SECRET%2FSAS%3D&se=1"
CLOUD_FETCH_URL_2 = "https://acct.blob.core.windows.net/results/chunk-2?sig=OTHER"


def fake_column(name, type_name, precision=None, scale=None):
    return NS(name=name, type_name=NS(value=type_name), type_precision=precision, type_scale=scale)


def keep_log_filters(test: unittest.TestCase):
    """Puts the log filters back after the test: the real `_get_workspace_client` adds one for the whole process."""
    for target in (logging.getLogger("databricks.sdk"), *logging.getLogger().handlers):
        test.addCleanup(setattr, target, "filters", list(target.filters))


class TestComponent(unittest.TestCase):
    def setUp(self):
        keep_log_filters(self)

    # set global time to 2010-10-10 - affects functions like datetime.now()
    @freeze_time("2010-10-10")
    # set KBC_DATADIR env to non-existing dir
    @mock.patch.dict(os.environ, {"KBC_DATADIR": "./non-existing-dir"})
    def test_run_no_cfg_fails(self):
        with self.assertRaises(ValueError):
            comp = Component()
            comp.run()

    # --- type mapping -----------------------------------------------------------------

    def test_convert_base_types(self):
        cases = {
            "DECIMAL(10,0)": SupportedDataTypes.NUMERIC,
            "DECIMAL(18,2)": SupportedDataTypes.NUMERIC,
            "NUMERIC": SupportedDataTypes.NUMERIC,
            "FLOAT": SupportedDataTypes.FLOAT,
            "REAL": SupportedDataTypes.FLOAT,
            "DOUBLE": SupportedDataTypes.FLOAT,
            "BIGINT": SupportedDataTypes.INTEGER,
            "BOOLEAN": SupportedDataTypes.BOOLEAN,
            "TIMESTAMP WITH TIME ZONE": SupportedDataTypes.TIMESTAMP,
            "DATE": SupportedDataTypes.DATE,
            "VARCHAR": SupportedDataTypes.STRING,
            # nested / complex types have no scalar equivalent -> STRING
            "INTEGER[]": SupportedDataTypes.STRING,
            "DECIMAL(10,2)[]": SupportedDataTypes.STRING,
            "STRUCT(a INTEGER, b VARCHAR)": SupportedDataTypes.STRING,
            "MAP(VARCHAR, INTEGER)": SupportedDataTypes.STRING,
        }
        for dtype, expected in cases.items():
            self.assertEqual(Component.convert_base_types(dtype), expected, msg=dtype)

    def test_to_base_type_preserves_length(self):
        cases = {
            "DECIMAL(4,2)": (SupportedDataTypes.NUMERIC, "4,2"),
            "DECIMAL(38, 18)": (SupportedDataTypes.NUMERIC, "38,18"),
            "VARCHAR(255)": (SupportedDataTypes.STRING, "255"),
            "BIGINT": (SupportedDataTypes.INTEGER, None),
            "DOUBLE": (SupportedDataTypes.FLOAT, None),
            "DATE": (SupportedDataTypes.DATE, None),
            # complex types -> STRING with NO length (no garbage from the inner parens)
            "DECIMAL(10,2)[]": (SupportedDataTypes.STRING, None),
            "INTEGER[]": (SupportedDataTypes.STRING, None),
            "STRUCT(a INTEGER, b VARCHAR)": (SupportedDataTypes.STRING, None),
            "MAP(VARCHAR, INTEGER)": (SupportedDataTypes.STRING, None),
        }
        for dtype, (expected_base, expected_len) in cases.items():
            bt = Component.to_base_type(dtype)["base"]
            self.assertEqual(bt.dtype, expected_base.value, msg=dtype)
            self.assertEqual(bt.length, expected_len, msg=dtype)

    # --- auth selection ---------------------------------------------------------------

    @mock.patch("component.WorkspaceClient")
    def test_get_workspace_client_pat(self, wc):
        comp = make_component(auth_type="pat", **{"#unity_catalog_token": "dapi-token"})
        comp._get_workspace_client()
        wc.assert_called_once_with(host="https://workspace.example.com", token="dapi-token")

    @mock.patch("component.WorkspaceClient")
    def test_get_workspace_client_service_principal(self, wc):
        comp = make_component(
            auth_type="service_principal",
            unity_catalog_client_id="client-id",
            **{"#unity_catalog_client_secret": "client-secret"},
        )
        comp._get_workspace_client()
        wc.assert_called_once_with(
            host="https://workspace.example.com",
            client_id="client-id",
            client_secret="client-secret",
        )

    @mock.patch("component.WorkspaceClient")
    def test_get_workspace_client_service_principal_with_port_uses_host_token_endpoint(self, wc):
        comp = make_component(
            auth_type="service_principal",
            unity_catalog_url="https://workspace.example.com:12345",
            unity_catalog_client_id="client-id",
            **{"#unity_catalog_client_secret": "client-secret"},
        )
        comp._get_workspace_client()

        strategy = wc.call_args.kwargs["credentials_strategy"]
        self.assertEqual(strategy.auth_type(), "oauth-m2m")
        cfg = NS(host="https://workspace.example.com:12345", client_id="client-id", client_secret="client-secret",
                 group_id=None, get_scopes_as_string=lambda: "all-apis")
        with mock.patch("component.oauth.ClientCredentials") as cc:
            strategy(cfg)
        # The workspace metadata names the host without the port, so the token URL must come from the config.
        self.assertEqual(cc.call_args.kwargs["token_url"], "https://workspace.example.com:12345/oidc/v1/token")
        self.assertEqual(cc.call_args.kwargs["client_id"], "client-id")

    @mock.patch("component.WorkspaceClient")
    def test_get_workspace_client_service_principal_port_without_scheme(self, wc):
        # The SDK accepts a host without https://, so the port must be found there too.
        comp = make_component(
            auth_type="service_principal",
            unity_catalog_url="workspace.example.com:12345",
            unity_catalog_client_id="client-id",
            **{"#unity_catalog_client_secret": "client-secret"},
        )
        comp._get_workspace_client()

        strategy = wc.call_args.kwargs["credentials_strategy"]
        cfg = NS(host="https://workspace.example.com:12345", client_id="client-id", client_secret="client-secret",
                 group_id=None, get_scopes_as_string=lambda: "all-apis")
        with mock.patch("component.oauth.ClientCredentials") as cc:
            strategy(cfg)
        self.assertEqual(cc.call_args.kwargs["token_url"], "https://workspace.example.com:12345/oidc/v1/token")

    @mock.patch("component.WorkspaceClient")
    def test_get_workspace_client_invalid_port_is_user_error(self, wc):
        for auth in ({"auth_type": "service_principal", "unity_catalog_client_id": "id"}, {"auth_type": "pat"}):
            comp = make_component(unity_catalog_url="https://workspace.example.com:84a3", **auth)
            with self.assertRaises(UserException, msg=auth["auth_type"]) as ctx:
                comp._get_workspace_client()
            self.assertIn("Invalid port in the Unity Catalog URL", str(ctx.exception))
        wc.assert_not_called()

    # --- query building & naming ------------------------------------------------------

    def test_get_query_workspace_query(self):
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT 1"})
        comp._workspace_result_glob = "/tmp/duckdb/dbx_result/*.parquet"
        self.assertEqual(
            comp.get_query(),
            "SELECT * FROM read_parquet('/tmp/duckdb/dbx_result/*.parquet')",
        )

    def test_get_query_all_data(self):
        comp = make_component(data_selection={"mode": "all_data"})
        comp.source_uri = "az://container/blob"
        self.assertEqual(comp.get_query(), "SELECT * FROM delta_scan('az://container/blob')")

    def test_get_query_select_columns_quotes_only_names_that_are_keywords(self):
        comp = make_component(
            data_selection={"mode": "select_columns", "columns": ["at", "Lambda", "order", "order_id", "price as p"]}
        )
        comp.source_uri = "az://container/blob"

        # at and lambda are keywords only from DuckDB 1.3.
        new_keywords = "at, Lambda" if ON_DUCKDB_1_2 else '"at", "Lambda"'
        self.assertEqual(
            " ".join(comp.get_query().split()),
            f"""SELECT {new_keywords}, "order", order_id, price as p FROM delta_scan('az://container/blob')""",
        )

    def test_selected_columns_named_as_keywords_can_be_read(self):
        comp = make_component(data_selection={"mode": "select_columns", "columns": ["at", "lambda", "unpack", "id"]})
        comp.source_uri = "unused"
        select_list = comp.get_query().split("FROM delta_scan")[0]
        conn = duckdb.connect()
        conn.execute('CREATE TABLE t AS SELECT 1 AS "at", 2 AS "lambda", 3 AS "unpack", 4 AS id')

        self.assertEqual(conn.execute(f"{select_list} FROM t").fetchall(), [(1, 2, 3, 4)])

    @unittest.skipIf(ON_DUCKDB_1_2, "DuckDB 1.2 writes this text itself, the query is not rewritten")
    def test_csv_export_writes_lists_structs_and_maps_as_duckdb_1_2_did(self):
        comp = make_component()
        comp._connection = duckdb.connect()
        query = """SELECT 7 AS id,
            ['ACME, Inc.', 'it''s', '', ' lead', NULL] AS tags,
            [['a, b'], [], NULL] AS nested,
            []::VARCHAR[] AS empty_list,
            NULL::VARCHAR[] AS no_list,
            ['a', 'b, c']::VARCHAR[2] AS fixed,
            {'name': 'ACME, Inc.', 'it''s': NULL, 'l': [1, 2]} AS s,
            row('x, y', 1) AS unnamed,
            map(['k,1', 'k2'], ['v 1', NULL]) AS m,
            [TIMESTAMP '2024-01-02 03:04:05.5', NULL] AS times,
            'plain, text' AS txt,
            [1] AS id"""

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.csv")
            csv_query = comp._with_nested_columns_as_duckdb_1_2_text(query)
            comp._connection.execute(f"COPY ({csv_query}) TO '{path}' (HEADER, DELIMITER ',', FORCE_QUOTE *)")
            with open(path) as f:
                written = f.read()

        # The text that the released 0.2.1 (DuckDB 1.2.0) wrote for the same query.
        self.assertEqual(
            written,
            "id,tags,nested,empty_list,no_list,fixed,s,unnamed,m,times,txt,id_1\n"
            '"7","[ACME, Inc., it\'s, ,  lead, NULL]","[[a, b], [], NULL]","[]",,"[a, b, c]",'
            '"{\'name\': ACME, Inc., \'it\'s\': NULL, \'l\': [1, 2]}","(x, y, 1)","{k,1=v 1, k2=NULL}",'
            '"[2024-01-02 03:04:05.5, NULL]","plain, text","[1]"\n',
        )

    def _export_to_csv(self, comp, query):
        comp._connection = duckdb.connect()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.csv")
            comp.create_out_table_definition = mock.Mock(return_value=NS(full_path=path))
            comp.write_manifest = mock.Mock()
            comp._export(query, "out")
            with open(path) as f:
                return f.read()

    def test_export_writes_nested_columns_to_the_csv_file_as_duckdb_1_2_did(self):
        comp = make_component()

        written = self._export_to_csv(comp, "SELECT 1 AS id, ['ACME, Inc.', 'Widgets'] AS tags, {'n': 'x y'} AS s")

        self.assertEqual(written, 'id,tags,s\n"1","[ACME, Inc., Widgets]","{\'n\': x y}"\n')

    def test_export_does_not_plan_a_query_without_nested_columns_once_more(self):
        comp = make_component()
        comp._with_nested_columns_as_duckdb_1_2_text = mock.Mock()

        written = self._export_to_csv(comp, "SELECT 1 AS id, 'a, b' AS t, 1.50::DECIMAL(10,2) AS d")

        self.assertEqual(written, 'id,t,d\n"1","a, b","1.50"\n')
        comp._with_nested_columns_as_duckdb_1_2_text.assert_not_called()

    @unittest.skipIf(ON_DUCKDB_1_2, "DuckDB 1.2 writes this text itself, the query is not rewritten")
    def test_csv_export_of_map_ignores_result_columns_named_as_its_lambda_parameters(self):
        comp = make_component()
        comp._connection = duckdb.connect()
        query = """SELECT {'key': 'wrong', 'value': 'data'} AS e0, 5 AS e1,
            map(['k', 'k2'], ['v', 'v2']) AS attributes, [map(['a'], [[1]])] AS deep"""

        rows = comp._connection.execute(comp._with_nested_columns_as_duckdb_1_2_text(query)).fetchall()

        self.assertEqual(rows, [("{'key': wrong, 'value': data}", 5, "{k=v, k2=v2}", "[{a=[1]}]")])

    def test_csv_export_writes_unions_as_duckdb_1_2_did(self):
        comp = make_component()
        query = """SELECT 7 AS id,
            union_value(l := ['ACME, Inc.', 'it''s', '', NULL]) AS in_list,
            union_value(s := {'name': 'x y, z', 't': [TIMESTAMP '2024-01-02 03:04:05']}) AS in_struct,
            union_value(m := map(['k,1'], ['v 1'])) AS in_map,
            union_value(txt := 'plain, text') AS scalar,
            union_value(txt := NULL::VARCHAR) AS null_member,
            NULL::UNION(txt VARCHAR, l VARCHAR[]) AS no_union,
            [union_value(l := ['a, b'])] AS list_of_unions,
            u FROM (SELECT unnest([union_value(l := ['a, b']), union_value(n := 5)::UNION(l VARCHAR[], n INT)]) AS u)"""

        written = self._export_to_csv(comp, query)

        # The text that the released 0.2.1 (DuckDB 1.2.0) wrote for the same query.
        row = (
            '"7","[ACME, Inc., it\'s, , NULL]","{\'name\': x y, z, \'t\': [2024-01-02 03:04:05]}","{k,1=v 1}",'
            '"plain, text","NULL",,"[[a, b]]",'
        )
        self.assertEqual(
            written,
            "id,in_list,in_struct,in_map,scalar,null_member,no_union,list_of_unions,u\n"
            f'{row}"[a, b]"\n{row}"5"\n',
        )

    def test_csv_export_keeps_query_without_nested_columns_as_it_is(self):
        comp = make_component()
        comp._connection = duckdb.connect()

        query = "SELECT 1 AS id, 'x' AS t"

        self.assertEqual(comp._with_nested_columns_as_duckdb_1_2_text(query), query)

    def test_duckdb_version_defaults_to_1_2_for_a_configuration_without_the_option(self):
        self.assertEqual(make_component().params.duckdb_version, DuckDBVersion.v1_2)
        self.assertEqual(make_component(duckdb_version="").params.duckdb_version, DuckDBVersion.v1_2)
        self.assertEqual(make_component(duckdb_version="1.3").params.duckdb_version, DuckDBVersion.v1_3)

    def test_unknown_duckdb_version_is_a_user_error(self):
        with self.assertRaises(UserException):
            make_component(duckdb_version="2.0")

    def test_interpreter_for_the_running_version_is_this_process(self):
        self.assertIsNone(component._interpreter_for(DuckDBVersion.v1_2, "1.2"))
        self.assertIsNone(component._interpreter_for(DuckDBVersion.v1_3, "1.3"))
        self.assertEqual(component._interpreter_for(DuckDBVersion.v1_3, "1.2"), component.DUCKDB_1_3_PYTHON)

    def _start_with(self, parameters, running="1.2", environ=None, python_exists=True):
        with tempfile.TemporaryDirectory() as datadir:
            with open(os.path.join(datadir, "config.json"), "w") as f:
                f.write(json.dumps({"parameters": parameters}))
            with mock.patch.dict(os.environ, {"KBC_DATADIR": datadir, **(environ or {})}), \
                    mock.patch("component._running_duckdb_line", return_value=running), \
                    mock.patch("component.os.path.exists", return_value=python_exists), \
                    mock.patch("component.os.execve") as execve:
                component._run_with_configured_duckdb()
        return execve

    def test_start_stays_in_this_process_without_the_option_and_for_the_running_version(self):
        self._start_with({}).assert_not_called()
        self._start_with({"duckdb_version": ""}).assert_not_called()
        self._start_with({"duckdb_version": "1.2"}).assert_not_called()
        self._start_with({"duckdb_version": "1.3"}, running="1.3").assert_not_called()

    def test_start_runs_the_component_again_with_the_interpreter_of_duckdb_1_3(self):
        execve = self._start_with({"duckdb_version": "1.3"})

        python, argv, env = execve.call_args.args
        self.assertEqual(python, component.DUCKDB_1_3_PYTHON)
        self.assertEqual(argv[:2], [component.DUCKDB_1_3_PYTHON, "-u"])
        self.assertEqual(env[component.ENGINE_SWITCHED_ENV], "1")

    def test_start_fails_instead_of_switching_twice_or_to_a_missing_interpreter(self):
        with self.assertRaises(UserException):
            self._start_with({"duckdb_version": "1.3"}, environ={component.ENGINE_SWITCHED_ENV: "1"})
        with self.assertRaises(UserException):
            self._start_with({"duckdb_version": "1.3"}, python_exists=False)

    def test_table_with_catalog_commits_is_reported_with_the_way_to_read_it(self):
        # The texts of DuckDB 1.2.0 and 1.3.2 for a table with the feature; 1.3.2 lists every unknown feature.
        for text in ('Unsupported: Unknown ReaderFeatures ["catalogManaged"]. Supported ReaderFeatures are [..]',
                     'Unsupported: Unknown ReaderFeatures: "catalogOwned-preview". Supported ReaderFeatures: ..',
                     'Unsupported: Unknown ReaderFeatures: "variantType", "catalogManaged". Supported ..'):
            with self.subTest(text=text), self.assertRaisesRegex(UserException, "Databricks SQL Query"):
                with Component._direct_read_errors():
                    raise duckdb.IOException(text)

    def test_other_duckdb_errors_are_not_changed(self):
        # A path or a column that only contains the name of a feature is not the feature.
        path = "az://c/invalid checkpoint: had a _last_checkpoint hint/unknown readerfeatures \"catalogmanaged\"/"
        for text in ("Could not open file",
                     f"While trying to read from delta table: '{path}'): Hit error: 2 with message (No files in log)",
                     'Unsupported: Unknown ReaderFeatures ["variantType"]. Supported ReaderFeatures are [..]',
                     'Referenced column "catalogManaged" not found'):
            with self.subTest(text=text), self.assertRaises(duckdb.IOException):
                with Component._direct_read_errors():
                    raise duckdb.IOException(text)

    def test_query_error_that_quotes_the_wording_of_a_feature_error_gets_no_hint(self):
        text = """Referenced column "x" not found. LINE 1: select 'unknown readerfeatures ["catalogmanaged"]', x"""

        with self.assertRaises(duckdb.BinderException):
            with Component._direct_read_errors():
                raise duckdb.BinderException(text)

    @unittest.skipUnless(ON_DUCKDB_1_2, "DuckDB 1.3 reads tables with V2 checkpoints")
    def test_v2_checkpoint_errors_of_duckdb_1_2_say_which_option_to_change(self):
        prefix = "Hit DeltaKernel FFI error (from: While trying to read from delta table: 'az://c/t/'): Hit error: "
        feature = prefix + '37 (UnsupportedError) with message (Unsupported: Unsupported ReaderFeatures ["V2Checkpoint"]'
        feature_later = prefix + '37 with message (Unsupported: Unsupported ReaderFeatures ["x", "V2Checkpoint"]'
        not_found = prefix + "41 (InvalidCheckpoint) with message (Invalid Checkpoint: Had a _last_checkpoint hint)"

        for text in (feature, feature_later):
            with self.subTest(text=text), self.assertRaisesRegex(UserException, "Set 'DuckDB Version' to 1.3"):
                with Component._direct_read_errors():
                    raise duckdb.IOException(text)
        # Also the error of a damaged log, so the advice is conditional.
        with self.assertRaisesRegex(UserException, "If the table uses V2 checkpoints"):
            with Component._direct_read_errors():
                raise duckdb.IOException(not_found)

    def test_previews_and_column_list_report_a_table_with_catalog_commits_the_same_way(self):
        error = duckdb.IOException('Unsupported: Unknown ReaderFeatures: "catalogManaged". Supported ..')
        actions = {
            "list_columns": {"mode": "all_data"},
            "table_preview": {"mode": "all_data"},
            "query_preview": {"mode": "custom_query", "query": "SELECT * FROM in_table"},
        }
        for action, data_selection in actions.items():
            comp = make_component(data_selection=data_selection)
            comp.source_uri = "az://container/blob"
            comp.init_connection = mock.Mock(return_value=mock.Mock(execute=mock.Mock(side_effect=error)))

            with self.subTest(action=action), self.assertRaisesRegex(UserException, "Databricks SQL Query"):
                # The undecorated method: the decorator prints the result and ends the process.
                getattr(Component, action).__wrapped__(comp)

    def test_component_refuses_to_run_on_another_duckdb_than_the_configured_one(self):
        other = "1.3" if ON_DUCKDB_1_2 else "1.2"
        parameters = {"source": {}, "data_selection": {}, "destination": {}, "duckdb_version": other}

        with mock.patch.object(component.ComponentBase, "__init__", return_value=None), \
                mock.patch.object(Component, "configuration", NS(parameters=parameters)):
            with self.assertRaisesRegex(UserException, f"asks for DuckDB {other}"):
                Component()

    @unittest.skipUnless(ON_DUCKDB_1_2, "at, lambda and unpack are keywords from DuckDB 1.3")
    def test_saved_custom_query_with_unquoted_at_lambda_unpack_runs_on_the_default_version(self):
        query = "SELECT at, lambda, unpack FROM in_table WHERE at > 0"
        comp = make_component(data_selection={"mode": "custom_query", "query": query})
        self.assertEqual(comp.params.duckdb_version, DuckDBVersion.v1_2)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.parquet")
            pq.write_table(pa.table({"at": [1], "lambda": [2], "unpack": [3]}), path)
            comp.source_uri = path
            sql = comp.get_query().replace("delta_scan(", "read_parquet(")
            with comp._custom_query_errors():
                rows = duckdb.connect().execute(sql).fetchall()

        self.assertEqual(rows, [(1, 2, 3)])

    @unittest.skipIf(ON_DUCKDB_1_2, "at is a keyword only from DuckDB 1.3")
    def test_custom_query_error_without_a_new_keyword_as_column_has_no_keyword_note(self):
        query = "SELECT ts AT TIME ZONE 'UTC', list_transform(l, lambda x: x + 1) FROM in_table WHERE"
        comp = make_component(data_selection={"mode": "custom_query", "query": query})

        with self.assertRaises(UserException) as raised:
            with comp._custom_query_errors():
                duckdb.connect().execute("SELECT 1 WHERE")

        self.assertNotIn("keywords", str(raised.exception))

    @unittest.skipIf(ON_DUCKDB_1_2, "at is a keyword only from DuckDB 1.3")
    def test_custom_query_with_a_new_keyword_as_column_says_how_to_fix_it(self):
        comp = make_component(data_selection={"mode": "custom_query", "query": "SELECT at FROM in_table"})
        conn = duckdb.connect()
        conn.execute('CREATE TABLE t AS SELECT 1 AS "at"')

        with self.assertRaisesRegex(UserException, "double quotes"):
            with comp._custom_query_errors():
                conn.execute("SELECT at FROM t")

    def test_get_query_custom_query_resolves_in_table_at_end_of_query(self):
        comp = make_component(data_selection={"mode": "custom_query", "query": "SELECT * FROM in_table"})
        comp.source_uri = "az://container/blob"
        self.assertEqual(comp.get_query(), "select * FROM delta_scan('az://container/blob')")

    def test_get_query_custom_query_resolves_in_table_before_where(self):
        comp = make_component(
            data_selection={"mode": "custom_query", "query": "SELECT id FROM\nin_table WHERE id > 1"}
        )
        comp.source_uri = "az://container/blob"
        self.assertEqual(comp.get_query(), "select id FROM delta_scan('az://container/blob') where id > 1")

    def test_get_query_custom_query_keeps_backslash_in_source_uri(self):
        comp = make_component(data_selection={"mode": "custom_query", "query": "SELECT * FROM in_table"})
        comp.source_uri = "az://container/data\\1x"
        self.assertEqual(comp.get_query(), "select * FROM delta_scan('az://container/data\\1x')")

    def test_get_query_custom_query_keeps_in_table_inside_quotes_and_comments(self):
        query = (
            "SELECT 'from in_table' AS label, \"from in_table\" AS c, id -- from in_table\n"
            "/* from in_table */ FROM in_table WHERE id > 0"
        )
        comp = make_component(data_selection={"mode": "custom_query", "query": query})
        comp.source_uri = "az://container/table"
        self.assertEqual(
            comp.get_query(),
            "select 'from in_table' as label, \"from in_table\" as c, id -- from in_table\n"
            "/* from in_table */ FROM delta_scan('az://container/table') where id > 0",
        )

    def test_get_query_custom_query_unknown_quoting_still_resolves_in_table(self):
        # Dollar quoting is not parsed; the odd apostrophe must not hide the placeholder (it resolved in 0.1.1).
        comp = make_component(
            data_selection={"mode": "custom_query", "query": "SELECT $$it's$$ AS l FROM in_table WHERE n = 'x'"}
        )
        comp.source_uri = "az://container/table"
        self.assertEqual(
            comp.get_query(), "select $$it's$$ as l FROM delta_scan('az://container/table') where n = 'x'"
        )

    def test_get_query_custom_query_dollar_quoted_string_between_two_placeholders(self):
        for literal in ("$$it's$$", "$t$it's$t$", "E'it\\'s'"):
            query = f"SELECT id FROM in_table WHERE a = {literal} AND id IN (SELECT id FROM in_table WHERE b = 'x')"
            comp = make_component(data_selection={"mode": "custom_query", "query": query})
            comp.source_uri = "az://container/table"
            self.assertEqual(
                comp.get_query(),
                f"select id FROM delta_scan('az://container/table') where a = {literal.lower()} and id in"
                " (select id FROM delta_scan('az://container/table') where b = 'x')",
                msg=literal,
            )

    def test_get_query_custom_query_dollar_signs_in_identifiers_are_not_quotes(self):
        query = "SELECT net$usd$ FROM in_table WHERE net$usd$ > 0 UNION ALL SELECT net$usd$ FROM in_table WHERE id > 1"
        comp = make_component(data_selection={"mode": "custom_query", "query": query})
        comp.source_uri = "az://container/table"
        self.assertEqual(comp.get_query().count("FROM delta_scan('az://container/table')"), 2)

    def test_get_query_custom_query_own_cte_called_in_table_resolves_as_in_0_1_1(self):
        # 0.1.1 replaced only "from in_table " (with the space); the last reference is the query's own CTE.
        query = "WITH in_table AS (SELECT * FROM in_table WHERE x > 1) SELECT * FROM in_table"
        comp = make_component(data_selection={"mode": "custom_query", "query": query})
        comp.source_uri = "az://container/table"
        self.assertEqual(
            comp.get_query(),
            "with in_table as (select * FROM delta_scan('az://container/table') where x > 1) select * from in_table",
        )

    def test_get_query_custom_query_own_cte_quoted_or_with_comment_resolves_as_in_0_1_1(self):
        cte = "select * FROM delta_scan('az://container/table') where x > 1"
        for query, expected in (
            (
                'WITH "in_table" AS (SELECT * FROM in_table WHERE x > 1) SELECT * FROM in_table',
                f'with "in_table" as ({cte}) select * from in_table',
            ),
            (
                "WITH in_table -- filtered\nAS (SELECT * FROM in_table WHERE x > 1) SELECT * FROM in_table",
                f"with in_table -- filtered\nas ({cte}) select * from in_table",
            ),
        ):
            comp = make_component(data_selection={"mode": "custom_query", "query": query})
            comp.source_uri = "az://container/table"
            self.assertEqual(comp.get_query(), expected)

    def test_get_query_custom_query_cte_only_mentioned_in_comment_or_string_still_resolves(self):
        for query in (
            "-- WITH in_table AS (filtered rows)\nSELECT * FROM in_table",
            "SELECT 'with in_table as (' AS t FROM in_table",
        ):
            comp = make_component(data_selection={"mode": "custom_query", "query": query})
            comp.source_uri = "az://container/table"
            self.assertTrue(comp.get_query().endswith("FROM delta_scan('az://container/table')"), msg=query)

    def test_get_query_custom_query_without_placeholder_keeps_literal(self):
        comp = make_component(data_selection={"mode": "custom_query", "query": "SELECT 'from in_table' AS x"})
        comp.source_uri = "az://container/table"
        self.assertEqual(comp.get_query(), "select 'from in_table' as x")

    def test_get_query_custom_query_keeps_qualified_in_table_column(self):
        query = "SELECT t.id FROM in_table t WHERE t.a IS DISTINCT FROM in_table.b"
        comp = make_component(data_selection={"mode": "custom_query", "query": query})
        comp.source_uri = "az://container/table"
        self.assertEqual(
            comp.get_query(),
            "select t.id FROM delta_scan('az://container/table') t where t.a is distinct from in_table.b",
        )

    def test_custom_query_with_in_table_in_a_literal_runs(self):
        comp = make_component(
            data_selection={"mode": "custom_query", "query": "SELECT 'from in_table' AS label, id FROM in_table"}
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.parquet")
            pq.write_table(pa.table({"id": [1]}), path)
            comp.source_uri = path
            sql = comp.get_query().replace("delta_scan(", "read_parquet(")
            self.assertEqual(duckdb.connect().execute(sql).fetchall(), [("from in_table", 1)])

    # --- custom query errors ----------------------------------------------------------

    def _run_custom_query(self, comp, sql):
        conn = duckdb.connect()
        with comp._custom_query_errors():
            conn.execute(sql)

    def test_custom_query_without_in_table_gets_hint(self):
        query = "SELECT * FROM my_catalog.default.test"
        comp = make_component(data_selection={"mode": "custom_query", "query": query})

        with self.assertRaises(UserException) as ctx:
            self._run_custom_query(comp, query)

        self.assertIn('Catalog "my_catalog" does not exist', str(ctx.exception))
        self.assertIn("SELECT * FROM in_table", str(ctx.exception))
        self.assertIn("'Databricks SQL Query' load type", str(ctx.exception))

    def test_custom_query_with_in_table_gets_no_hint(self):
        comp = make_component(data_selection={"mode": "custom_query", "query": "SELECT nope FROM in_table"})

        with self.assertRaises(UserException) as ctx:
            self._run_custom_query(comp, "SELECT nope FROM range(1)")

        self.assertIn("The custom query failed", str(ctx.exception))
        self.assertNotIn("Databricks SQL Query", str(ctx.exception))

    def test_query_errors_in_other_modes_are_not_changed(self):
        comp = make_component(data_selection={"mode": "all_data"})

        with self.assertRaises(duckdb.CatalogException):
            self._run_custom_query(comp, "SELECT * FROM missing_table")

    # --- connection setup -------------------------------------------------------------

    @mock.patch("component.os.makedirs")
    @mock.patch("component.duckdb.connect")
    def test_workspace_query_connection_skips_source_credentials(self, _connect, _md):
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT 1"})
        comp.build_connection_query = mock.MagicMock()

        comp.init_connection()

        comp.build_connection_query.assert_not_called()

    @mock.patch("component.os.makedirs")
    @mock.patch("component.duckdb.connect")
    def test_table_preview_connection_loads_source_credentials_in_workspace_query_mode(self, connect, _md):
        # The Table preview button reads the selected table even when the row runs a Databricks SQL query.
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT 1"})
        comp.build_connection_query = mock.MagicMock(return_value="CREATE SECRET ...")

        comp.init_connection(needs_source=True)

        comp.build_connection_query.assert_called_once()
        connect.return_value.execute.assert_any_call("CREATE SECRET ...")

    # --- Databricks errors ------------------------------------------------------------

    @staticmethod
    def _workspace_with_credentials_error(error):
        w = mock.MagicMock()
        w.tables.get.return_value = NS(table_id="t1")
        w.temporary_table_credentials.generate_temporary_table_credentials.side_effect = error
        return w

    def test_temp_credentials_refused_gets_table_type_hint(self):
        comp = make_component(source={"catalog": "cat", "schema_name": "sch", "table": "tbl"})
        w = self._workspace_with_credentials_error(
            dbx_errors.platform.InvalidParameterValue("Credential vending is not supported for this table.")
        )

        with self.assertRaises(UserException) as ctx:
            comp._get_temp_credentials(w)

        message = str(ctx.exception)
        self.assertIn("cat.sch.tbl", message)
        self.assertIn("Credential vending is not supported for this table.", message)
        self.assertIn("Delta Sharing", message)

    def test_temp_credentials_temporary_error_has_no_table_type_hint(self):
        comp = make_component(source={"catalog": "cat", "schema_name": "sch", "table": "tbl"})
        w = self._workspace_with_credentials_error(dbx_errors.platform.TemporarilyUnavailable("try again later"))

        with self.assertRaises(dbx_errors.platform.TemporarilyUnavailable):
            comp._get_temp_credentials(w)

    def test_temp_credentials_permission_denied_names_privilege(self):
        comp = make_component(source={"catalog": "cat", "schema_name": "sch", "table": "tbl"})
        w = self._workspace_with_credentials_error(dbx_errors.platform.PermissionDenied("no access"))

        with self.assertRaises(UserException) as ctx:
            comp._get_temp_credentials(w)

        self.assertIn("Permission denied: no access", str(ctx.exception))
        self.assertIn("EXTERNAL USE SCHEMA", str(ctx.exception))

    def test_table_lookup_error_has_no_credentials_hint(self):
        comp = make_component(source={"catalog": "cat", "schema_name": "sch", "table": "tbl"})
        w = mock.MagicMock()
        w.tables.get.side_effect = dbx_errors.platform.NotFound("Table 'cat.sch.tbl' does not exist.")

        with self.assertRaises(dbx_errors.platform.NotFound):
            comp._get_temp_credentials(w)

    def test_run_reports_databricks_error_as_user_error(self):
        comp = make_component(data_selection={"mode": "all_data"})
        comp.init_connection = mock.MagicMock(
            side_effect=dbx_errors.platform.NotFound("Table 'cat.sch.tbl' does not exist.")
        )

        with self.assertRaises(UserException) as ctx:
            comp.run()

        self.assertEqual("Databricks request failed: Table 'cat.sch.tbl' does not exist.", str(ctx.exception))

    @mock.patch("databricks.sdk.oauth.requests.post")
    def test_databricks_authentication_failure_is_user_error(self, post):
        post.return_value = NS(
            ok=False,
            status_code=401,
            headers={"Content-Type": "application/json"},
            json=lambda: {"error": "invalid_client", "error_description": "Client authentication failed"},
        )
        strategy = Component._oauth_m2m_on_host("https://workspace.example.com:44314")
        cfg = mock.MagicMock(client_id="id", client_secret="secret", group_id=None)
        cfg.get_scopes_as_string.return_value = "all-apis"
        provider = strategy(cfg)

        with self.assertRaises(UserException) as ctx:
            with Component._databricks_errors():
                provider()

        self.assertEqual(
            "Databricks authentication failed: invalid_client: Client authentication failed", str(ctx.exception)
        )

    def test_value_error_outside_databricks_sdk_is_not_changed(self):
        with self.assertRaises(ValueError):
            with Component._databricks_errors():
                raise ValueError("bug in the component")

    def test_get_table_name_fallback_for_workspace_query(self):
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT 1"})
        self.assertEqual(comp.get_table_name(), "query_result")

    def test_get_table_name_uses_destination(self):
        comp = make_component(destination={"table_name": "my_out"})
        self.assertEqual(comp.get_table_name(), "my_out")

    # --- workspace query execution ----------------------------------------------------

    def test_execute_workspace_query_requires_warehouse(self):
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT 1"})
        with self.assertRaises(UserException):
            comp._execute_workspace_query("SELECT 1")

    def test_execute_workspace_query_requires_query(self):
        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        with self.assertRaises(UserException):
            comp._execute_workspace_query("")

    @mock.patch("component.pq")
    @mock.patch("component.pa")
    @mock.patch("component.requests")
    @mock.patch("component.os.makedirs")
    def test_execute_workspace_query_success_multichunk(self, _md, req, _pa, pq):
        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        req.get.return_value.content = b""
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        # first chunk points to a second chunk, second one ends the paging
        w.statement_execution.execute_statement.return_value = fake_response(
            StatementState.SUCCEEDED, external_links=[fake_link()], next_chunk_index=1
        )
        w.statement_execution.get_statement_result_chunk_n.return_value = NS(
            external_links=[fake_link(url="https://presigned/chunk2")], next_chunk_index=None
        )

        glob = comp._execute_workspace_query("SELECT 1")

        self.assertTrue(glob.endswith(os.path.join("dbx_result", "*.parquet")))
        self.assertEqual(req.get.call_count, 2)
        self.assertEqual(pq.write_table.call_count, 2)
        w.statement_execution.get_statement_result_chunk_n.assert_called_once_with("stmt-1", 1)
        # presigned download must carry an explicit timeout
        self.assertEqual(req.get.call_args.kwargs.get("timeout"), (10, 300))

    def test_execute_workspace_query_download_error_raises_userexception(self):
        import requests

        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        w.statement_execution.execute_statement.return_value = fake_response(
            StatementState.SUCCEEDED, external_links=[fake_link()], next_chunk_index=None
        )
        # patch only requests.get so the real requests.RequestException hierarchy stays intact
        with mock.patch("component.requests.get", side_effect=requests.ConnectionError("boom")):
            with self.assertRaises(UserException) as ctx:
                comp._execute_workspace_query("SELECT 1")
        msg = str(ctx.exception)
        self.assertIn("Failed to download query result", msg)
        self.assertIn("ConnectionError", msg)
        self.assertNotIn("boom", msg)  # raw exception text must not leak

    def test_execute_workspace_query_download_error_does_not_leak_sas_url(self):
        import requests

        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        secret_url = "https://acct.blob.core.windows.net/x?sig=SECRETSAS&se=2026"
        w.statement_execution.execute_statement.return_value = fake_response(
            StatementState.SUCCEEDED, external_links=[fake_link(url=secret_url)], next_chunk_index=None
        )
        http_err = requests.HTTPError(
            f"403 Client Error: Forbidden for url: {secret_url}", response=mock.MagicMock(status_code=403)
        )
        with mock.patch("component.requests.get", side_effect=http_err):
            with self.assertRaises(UserException) as ctx:
                comp._execute_workspace_query("SELECT 1")
        msg = str(ctx.exception)
        self.assertNotIn("SECRETSAS", msg)
        self.assertNotIn("sig=", msg)
        self.assertIn("HTTP 403", msg)

    def _run_two_chunk_query(self):
        """Runs a two-chunk workspace query with the download mocked; returns the two `requests.get` calls."""
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"})
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        w.statement_execution.execute_statement.return_value = fake_response(
            StatementState.SUCCEEDED,
            external_links=[fake_link(url=CLOUD_FETCH_URL_1, headers={"x-ms-version": "2021-08-06"})],
            next_chunk_index=1,
        )
        w.statement_execution.get_statement_result_chunk_n.return_value = NS(
            external_links=[fake_link(url=CLOUD_FETCH_URL_2)], next_chunk_index=None
        )
        with (
            mock.patch("component.pq"),
            mock.patch("component.pa"),
            mock.patch("component.os.makedirs"),
            mock.patch("component.requests.get") as get,
        ):
            get.return_value.content = b""
            comp._execute_workspace_query("SELECT 1")
        return get.call_args_list

    def test_execute_workspace_query_keeps_urllib3_request_lines_out_of_the_debug_log(self):
        urllib3_logger = logging.getLogger("urllib3.connectionpool")
        self.addCleanup(urllib3_logger.setLevel, urllib3_logger.level)
        # debug mode: urllib3 logs the whole request line of each download, the signature included
        urllib3_logger.setLevel(logging.DEBUG)

        first, second = self._run_two_chunk_query()

        self.assertFalse(urllib3_logger.isEnabledFor(logging.DEBUG))
        self.assertEqual((first.args[0], second.args[0]), (CLOUD_FETCH_URL_1, CLOUD_FETCH_URL_2))
        self.assertEqual(first.kwargs["headers"], {"x-ms-version": "2021-08-06"})

    def test_execute_workspace_query_first_wait_fits_the_poll_timeout(self):
        for poll_timeout, expected in ((25, "25s"), (1200, "30s"), (0, "5s")):
            comp = make_component(
                data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
            )
            w = mock.MagicMock()
            comp._get_workspace_client = lambda w=w: w
            w.statement_execution.execute_statement.side_effect = UserException("stop after the submission")
            with self.assertRaises(UserException):
                comp._execute_workspace_query("SELECT 1", poll_timeout=poll_timeout)
            self.assertEqual(
                w.statement_execution.execute_statement.call_args.kwargs["wait_timeout"], expected, msg=poll_timeout
            )

    @mock.patch("component.time.sleep")
    def test_execute_workspace_query_poll_timeout_cancels(self, _sleep):
        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        w.statement_execution.execute_statement.return_value = fake_response(StatementState.RUNNING)
        w.statement_execution.get_statement.return_value = fake_response(StatementState.RUNNING)
        with self.assertRaises(UserException) as ctx:
            comp._execute_workspace_query("SELECT 1", poll_timeout=0)
        w.statement_execution.cancel_execution.assert_called_once_with("stmt-1")
        self.assertIn("cancelled", str(ctx.exception))

    @mock.patch("component.pq")
    @mock.patch("component.pa")
    @mock.patch("component.requests")
    @mock.patch("component.time.sleep")
    @mock.patch("component.os.makedirs")
    def test_execute_workspace_query_polls_until_succeeded(self, _md, sleep, req, _pa, pq):
        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        req.get.return_value.content = b""
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        w.statement_execution.execute_statement.return_value = fake_response(StatementState.PENDING)
        w.statement_execution.get_statement.side_effect = [
            fake_response(StatementState.RUNNING),
            fake_response(StatementState.SUCCEEDED, external_links=[fake_link()], next_chunk_index=None),
        ]

        comp._execute_workspace_query("SELECT 1")

        self.assertEqual(w.statement_execution.get_statement.call_count, 2)
        self.assertEqual(pq.write_table.call_count, 1)
        self.assertTrue(sleep.called)

    @mock.patch("component.os.makedirs")
    def test_execute_workspace_query_failed_state_raises(self, _md):
        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        w.statement_execution.execute_statement.return_value = fake_response(
            StatementState.FAILED, error="table not found"
        )
        with self.assertRaises(UserException) as ctx:
            comp._execute_workspace_query("SELECT 1")
        self.assertIn("table not found", str(ctx.exception))

    @mock.patch("component.pq")
    @mock.patch("component.pa")
    @mock.patch("component.requests")
    @mock.patch("component.os.makedirs")
    def test_execute_workspace_query_empty_result_writes_empty_parquet(self, _md, req, _pa, pq):
        comp = make_component(
            data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"}
        )
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        w.statement_execution.execute_statement.return_value = fake_response(
            StatementState.SUCCEEDED,
            external_links=[],
            next_chunk_index=None,
            columns=[fake_column("a", "STRING"), fake_column("b", "LONG")],
        )

        comp._execute_workspace_query("SELECT 1")

        # no chunks downloaded, but one empty parquet written from the manifest schema
        req.get.assert_not_called()
        self.assertEqual(pq.write_table.call_count, 1)

    @mock.patch("component.requests")
    def test_execute_workspace_query_empty_result_keeps_duplicate_column_names(self, req):
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT 1", "warehouse_id": "wh1"})
        w = mock.MagicMock()
        comp._get_workspace_client = lambda: w
        w.statement_execution.execute_statement.return_value = fake_response(
            StatementState.SUCCEEDED,
            external_links=[],
            next_chunk_index=None,
            columns=[fake_column("id", "LONG"), fake_column("id", "LONG"), fake_column("n", "STRING")],
        )
        with tempfile.TemporaryDirectory() as tmp, mock.patch("component.DUCK_DB_DIR", tmp):
            result_glob = comp._execute_workspace_query("SELECT 1")
            names = [c[0] for c in duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{result_glob}')").fetchall()]
        self.assertEqual(names, ["id", "id_1", "n"])

    def test_arrow_type_from_column(self):
        cases = {
            ("STRING", None, None): pa.string(),
            ("LONG", None, None): pa.int64(),
            ("INT", None, None): pa.int32(),
            ("DOUBLE", None, None): pa.float64(),
            ("FLOAT", None, None): pa.float32(),
            ("BOOLEAN", None, None): pa.bool_(),
            ("DATE", None, None): pa.date32(),
            ("TIMESTAMP", None, None): pa.timestamp("us"),
            ("DECIMAL", 10, 2): pa.decimal128(10, 2),
            ("ARRAY", None, None): pa.string(),  # unmapped -> string
        }
        for (type_name, precision, scale), expected in cases.items():
            col = fake_column("c", type_name, precision, scale)
            self.assertEqual(Component._arrow_type_from_column(col), expected, msg=type_name)

    # --- azure storage port -----------------------------------------------------------

    def test_abs_connection_query_without_port_has_no_endpoint(self):
        comp = make_component(
            access_method="direct_storage",
            provider="abs",
            abs_account_name="acct",
            **{"#abs_sas_token": "sv=2024"},
        )
        query = comp.build_connection_query()
        self.assertIn("AccountName=acct;SharedAccessSignature=sv=2024", query)
        self.assertNotIn("BlobEndpoint", query)

    def test_abs_connection_query_with_port_sets_blob_endpoint(self):
        comp = make_component(
            access_method="direct_storage",
            provider="abs",
            abs_account_name="acct",
            abs_port=10000,
            **{"#abs_sas_token": "sv=2024"},
        )
        query = comp.build_connection_query()
        self.assertIn("BlobEndpoint=https://acct.blob.core.windows.net:10000", query)

    def test_abfss_to_blob_keeps_port(self):
        self.assertEqual(
            Component._abfss_to_blob("abfss://cont@acct.dfs.core.windows.net:10000/schema/table"),
            ("acct", "https://acct.blob.core.windows.net:10000", "az://cont/schema/table"),
        )

    def test_abfss_to_blob_without_port_keeps_url(self):
        url = "abfss://cont@acct.dfs.core.windows.net/schema/table"
        self.assertEqual(Component._abfss_to_blob(url), ("acct", None, url))

    def test_abfss_to_blob_rejects_unexpected_url(self):
        for url in ("abfss://acct.dfs.core.windows.net/table", "https://acct/table"):
            with self.assertRaises(UserException, msg=url):
                Component._abfss_to_blob(url)

    def test_abfss_to_blob_rejects_invalid_port(self):
        with self.assertRaises(UserException):
            Component._abfss_to_blob("abfss://cont@acct.dfs.core.windows.net:nope/table")

    def test_abfss_to_blob_falls_back_to_configured_port(self):
        # A private-endpoint workspace can return a portless URL even when storage is not on 443.
        self.assertEqual(
            Component._abfss_to_blob("abfss://cont@acct.dfs.core.windows.net/schema/table", 12345),
            ("acct", "https://acct.blob.core.windows.net:12345", "az://cont/schema/table"),
        )

    def test_abfss_to_blob_url_port_wins_over_fallback(self):
        self.assertEqual(
            Component._abfss_to_blob("abfss://cont@acct.dfs.core.windows.net:8443/schema/table", 12345)[1],
            "https://acct.blob.core.windows.net:8443",
        )

    def test_unity_catalog_uses_blob_endpoint_with_port_from_url(self):
        comp = make_component()
        comp._get_workspace_client = lambda: mock.MagicMock()
        comp._get_temp_credentials = lambda w: NS(
            url="abfss://cont@acct.dfs.core.windows.net:10000/schema/table",
            aws_temp_credentials=None,
            azure_user_delegation_sas=NS(sas_token="sv=2024"),
        )

        query = comp.build_connection_query()

        # The abfss/DFS route cannot honour the port, so the data is addressed over blob instead.
        self.assertEqual(comp.source_uri, "az://cont/schema/table")
        self.assertIn("AccountName=acct;", query)
        self.assertIn("BlobEndpoint=https://acct.blob.core.windows.net:10000", query)

    def test_unity_catalog_without_port_is_unchanged(self):
        comp = make_component()
        comp._get_workspace_client = lambda: mock.MagicMock()
        comp._get_temp_credentials = lambda w: NS(
            url="abfss://cont@acct.dfs.core.windows.net/schema/table",
            aws_temp_credentials=None,
            azure_user_delegation_sas=NS(sas_token="sv=2024"),
        )

        query = comp.build_connection_query()

        # No port anywhere: the abfss URL and the plain connection string stay exactly as before.
        self.assertEqual(comp.source_uri, "abfss://cont@acct.dfs.core.windows.net/schema/table")
        self.assertIn("CONNECTION_STRING 'AccountName=acct;SharedAccessSignature=sv=2024'", query)
        self.assertNotIn("BlobEndpoint", query)

    def test_unity_catalog_portless_url_uses_configured_port(self):
        # A private-endpoint workspace can return a portless URL, so abs_port is the only source of the port.
        comp = make_component(abs_port=12345)
        comp._get_workspace_client = lambda: mock.MagicMock()
        comp._get_temp_credentials = lambda w: NS(
            url="abfss://cont@acct.dfs.core.windows.net/schema/table",
            aws_temp_credentials=None,
            azure_user_delegation_sas=NS(sas_token="sv=2024"),
        )

        query = comp.build_connection_query()

        self.assertEqual(comp.source_uri, "az://cont/schema/table")
        self.assertIn("BlobEndpoint=https://acct.blob.core.windows.net:12345", query)

    def test_unity_catalog_prefers_url_port_over_configured_port(self):
        comp = make_component(abs_port=10000)
        comp._get_workspace_client = lambda: mock.MagicMock()
        comp._get_temp_credentials = lambda w: NS(
            url="abfss://cont@acct.dfs.core.windows.net:8443/schema/table",
            aws_temp_credentials=None,
            azure_user_delegation_sas=NS(sas_token="sv=2024"),
        )

        query = comp.build_connection_query()

        self.assertIn("BlobEndpoint=https://acct.blob.core.windows.net:8443", query)
        self.assertNotIn("10000", query)

    def test_direct_storage_abs_source_uri_ignores_port(self):
        comp = make_component(
            access_method="direct_storage",
            provider="abs",
            abs_account_name="acct",
            abs_port=10000,
            source={"container_name": "cont", "blob_name": "tbl"},
        )
        self.assertEqual(comp.build_source_uri(), "az://cont/tbl")

    def test_abs_port_empty_string_is_none(self):
        comp = make_component(abs_port="")
        self.assertIsNone(comp.params.abs_port)

    def test_abs_port_out_of_range_raises_user_exception(self):
        with self.assertRaises(UserException):
            make_component(abs_port=99999)

    # --- debug logging ----------------------------------------------------------------

    def test_unity_catalog_debug_log_reports_url_and_target(self):
        comp = make_component()
        comp._get_workspace_client = lambda: mock.MagicMock()
        comp._get_temp_credentials = lambda w: NS(
            url="abfss://cont@acct.dfs.core.windows.net:10000/schema/table",
            aws_temp_credentials=None,
            azure_user_delegation_sas=NS(sas_token="sv=2024&sig=SECRETSAS"),
            expiration_time=1700000000,
        )

        with self.assertLogs(level="DEBUG") as logs:
            comp.build_connection_query()
        output = "\n".join(logs.output)

        # what Unity Catalog returned
        self.assertIn("abfss://cont@acct.dfs.core.windows.net:10000/schema/table", output)
        self.assertIn("azure_user_delegation_sas", output)
        self.assertIn("acct", output)
        # where the read is actually addressed
        self.assertIn("az://cont/schema/table", output)
        self.assertIn("BlobEndpoint 'https://acct.blob.core.windows.net:10000'", output)
        # the SAS token itself must never be logged
        self.assertNotIn("SECRETSAS", output)
        self.assertNotIn("sig=", output)

    def test_unity_catalog_debug_log_notes_overridden_port(self):
        comp = make_component(abs_port=10000)
        comp._get_workspace_client = lambda: mock.MagicMock()
        comp._get_temp_credentials = lambda w: NS(
            url="abfss://cont@acct.dfs.core.windows.net:8443/schema/table",
            aws_temp_credentials=None,
            azure_user_delegation_sas=NS(sas_token="sv=2024"),
        )

        with self.assertLogs(level="DEBUG") as logs:
            comp.build_connection_query()

        self.assertIn("overridden", "\n".join(logs.output).lower())

    # --- sync action ------------------------------------------------------------------

    def test_list_warehouses(self):
        comp = make_component()
        w = mock.MagicMock()
        w.warehouses.list.return_value = [NS(id="wh1", name="Small"), NS(id="wh2", name="Large")]
        comp._get_workspace_client = lambda: w
        # call the undecorated method (the @sync_action wrapper needs ComponentBase internals)
        result = Component.list_warehouses.__wrapped__(comp)
        self.assertEqual([(e.value, e.label) for e in result], [("wh1", "Small"), ("wh2", "Large")])

    def test_list_columns_in_workspace_query_mode_lists_query_result_columns(self):
        # The primary key options must be the columns of the query result, not of the source table.
        comp = make_component(
            source={"catalog": "cat", "schema_name": "sch", "table": "tbl"},
            data_selection={
                "mode": "workspace_query",
                "query": "SELECT 1 AS customer_id, 2 AS n ;\n",
                "warehouse_id": "w",
            },
        )
        described = pa.table({"col_name": ["customer_id", "n"], "data_type": ["int", "int"], "comment": [None, None]})
        with tempfile.TemporaryDirectory() as tmp:
            pq.write_table(described, os.path.join(tmp, "chunk_0.parquet"))
            comp._execute_workspace_query = mock.MagicMock(return_value=os.path.join(tmp, "*.parquet"))
            comp.init_connection = mock.MagicMock(side_effect=lambda **kwargs: duckdb.connect())

            result = Component.list_columns.__wrapped__(comp)

        self.assertEqual([(e.value, e.label) for e in result], [("customer_id", "customer_id (int)"), ("n", "n (int)")])
        comp.init_connection.assert_called_once_with()
        # The warehouse describes the query; it does not run it.
        comp._execute_workspace_query.assert_called_once_with(
            "DESCRIBE QUERY SELECT 1 AS customer_id, 2 AS n", poll_timeout=25
        )

    def test_list_columns_in_workspace_query_mode_offers_the_exported_names_of_duplicate_columns(self):
        # A join without aliases returns "id" twice; the export reads the staged parquet and renames the copies.
        names = ["id", "id", "ID", "id_1", "n"]
        comp = make_component(data_selection={"mode": "workspace_query", "query": "SELECT ...", "warehouse_id": "w"})
        described = pa.table({"col_name": names, "data_type": ["int"] * len(names)})
        with tempfile.TemporaryDirectory() as tmp:
            pq.write_table(described, os.path.join(tmp, "chunk_0.parquet"))
            comp._execute_workspace_query = mock.MagicMock(return_value=os.path.join(tmp, "chunk_*.parquet"))
            comp.init_connection = mock.MagicMock(side_effect=lambda **kwargs: duckdb.connect())

            result = Component.list_columns.__wrapped__(comp)

        # The names DuckDB gives these columns when the job reads the staged result.
        self.assertEqual([e.value for e in result], ["id", "id_1", "ID_2", "id_1_1", "n"])
        self.assertEqual(result[1].label, "id_1 (int)")

    def test_list_columns_in_workspace_query_mode_needs_a_query(self):
        comp = make_component(data_selection={"mode": "workspace_query", "query": " ; ", "warehouse_id": "w"})
        comp._execute_workspace_query = mock.MagicMock()
        with self.assertRaises(UserException):
            Component.list_columns.__wrapped__(comp)
        comp._execute_workspace_query.assert_not_called()



def sdk_debug_dump(body: dict) -> str:
    """The text the Databricks SDK logs at DEBUG for an API answer, made by the SDK's own formatter."""
    response = requests.Response()
    response.status_code = 200
    response.reason = "OK"
    response._content = json.dumps(body).encode()
    response.request = requests.Request("POST", "https://dbx.example/api", data='{"operation": "READ"}').prepare()
    return RoundTrip(response, False, 96).generate()


class TestSdkSecretsLogFilter(unittest.TestCase):
    LONG = "x" * 300

    def setUp(self):
        keep_log_filters(self)

    @staticmethod
    def _filtered(message, args=None, name="databricks.sdk", level=logging.WARNING):
        record = logging.LogRecord(name, level, __file__, 1, message, args, None)
        _SdkSecretsLogFilter().filter(record)
        return record.getMessage()

    def test_debug_records_of_the_sdk_are_dropped_and_the_others_stay(self):
        dump = sdk_debug_dump({"azure_user_delegation_sas": {"sas_token": "SECRET"}, "new_secret_field": "SECRET"})
        for name in ("databricks", "databricks.sdk", "databricks.sdk.oauth"):
            with self.subTest(name=name):
                record = logging.LogRecord(name, logging.DEBUG, __file__, 1, dump, None, None)
                self.assertFalse(_SdkSecretsLogFilter().filter(record))
                # a debug message that cannot even be formatted is dropped too, without an error
                broken = logging.LogRecord(name, logging.DEBUG, __file__, 1, "%s %s", ("one",), None)
                self.assertFalse(_SdkSecretsLogFilter().filter(broken))
                for level in (logging.INFO, logging.WARNING, logging.ERROR):
                    kept = logging.LogRecord(name, level, __file__, 1, "Configured %s authentication", ("pat",), None)
                    self.assertTrue(_SdkSecretsLogFilter().filter(kept))
                    self.assertEqual(kept.getMessage(), "Configured pat authentication")
        for name in ("root", "component", "urllib3.connectionpool", "databricksx"):
            with self.subTest(name=name):
                record = logging.LogRecord(name, logging.DEBUG, __file__, 1, dump, None, None)
                self.assertTrue(_SdkSecretsLogFilter().filter(record))
                self.assertEqual(record.getMessage(), dump)

    def test_installed_filter_keeps_the_sdk_debug_output_out_of_the_log(self):
        root = logging.getLogger()
        handler = logging.Handler()
        handler.emit = mock.Mock()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        for name in ("databricks.sdk", "databricks.sdk.oauth", "component"):
            logger = logging.getLogger(name)
            self.addCleanup(logger.setLevel, logger.level)
            logger.setLevel(logging.DEBUG)
        self.addCleanup(setattr, logging.getLogger("databricks.sdk"), "filters", list(logging.getLogger("databricks.sdk").filters))
        _SdkSecretsLogFilter.install()

        logging.getLogger("databricks.sdk").debug(sdk_debug_dump({"sas_token": "SECRET", "other": "SECRET"}))
        logging.getLogger("databricks.sdk.oauth").debug("token answer SECRET")
        logging.getLogger("databricks.sdk").warning('retrying, "sas_token": "SECRET"')
        logging.getLogger("component").debug("own debug line")

        messages = [call.args[0].getMessage() for call in handler.emit.call_args_list]
        self.assertEqual(messages, ['retrying, "sas_token": "**REDACTED**"', "own debug line"])

    def test_temporary_table_credentials_of_every_cloud_are_hidden(self):
        answers = {
            "azure": {"azure_user_delegation_sas": {"sas_token": "sv=2026&sig=SECRET" + self.LONG}},
            "azure_aad": {"azure_aad": {"aad_token": "SECRET" + self.LONG}},
            "aws": {
                "aws_temp_credentials": {
                    "access_key_id": "SECRET-ID",
                    "secret_access_key": "SECRET-KEY",
                    "session_token": "SECRET" + self.LONG,
                    "access_point": "SECRET-POINT",
                }
            },
            "gcp": {"gcp_oauth_token": {"oauth_token": "SECRET" + self.LONG}},
            "r2": {"r2_temp_credentials": {"access_key_id": "SECRET-ID", "secret_access_key": "SECRET-KEY"}},
            "quotes": {"azure_user_delegation_sas": {"sas_token": 'a"b SECRET \\ c'}},
        }
        for cloud, credentials in answers.items():
            with self.subTest(cloud=cloud):
                dump = sdk_debug_dump({**credentials, "expiration_time": 1767000000000, "url": "abfss://c@a/t"})
                self.assertIn("SECRET", dump)

                output = self._filtered(dump)

                self.assertNotIn("SECRET", output)
                self.assertNotIn("more bytes", output)
                self.assertIn("**REDACTED**", output)
                for kept in ('"operation": "READ"', "< 200 OK", '"expiration_time": 1767000000000', "abfss://c@a/t"):
                    self.assertIn(kept, output)

    def test_result_link_and_its_headers_are_hidden(self):
        link = {
            "external_link": CLOUD_FETCH_URL_1,
            "http_headers": {"x-amz-server-side-encryption-customer-key": "SECRET", "x-odd": 'SECRET } "q"'},
            "row_count": 5,
        }
        output = self._filtered(sdk_debug_dump({"result": {"external_links": [link]}, "status": {"state": "OK"}}))

        self.assertIn('"external_link": "https://acct.blob.core.windows.net/**REDACTED**"', output)
        self.assertIn('"http_headers": "**REDACTED**"', output)
        self.assertNotIn("x-amz-server-side-encryption-customer-key", output)
        for kept in ('"row_count": 5', '"state": "OK"'):
            self.assertIn(kept, output)
        for secret in ("SECRET", "/results", "sig=", "more bytes"):
            self.assertNotIn(secret, output)

    def test_bodies_the_sdk_could_not_read_as_json_and_odd_shapes_are_hidden(self):
        cut = "... (279 more bytes)"
        for message in (
            '< {"azure_user_delegation_sas": {"sas_token": "sv=2026&sig=SECRET' + cut,
            '< {"access_key_id": "SECRET-ID", "secret_access_key": "SECRET' + cut,
            '< {"external_link": "https://h/p?sig=SECRET", "http_headers": {"k": "SECRET"}} trailing',
            '< {"http_headers": {"a": {"b": "SECRET"}, "c": ["SECRET"], "k:": "SECRET"}, "row_count": 5}',
            '< {"http_headers": [{"name": "x", "value": "SECRET"}], "row_count": 5}',
            '< {"http_headers": {"k": "SECRET' + cut,
            '< {"sas_token" : "SECRET", "id_token": "SECRET"}',
            '< {"external_link": "https://user:SECRET@h.example/p"}',
            "GET /api\n> * Authorization: Bearer SECRET\n> * Accept: application/json\n< 200 OK",
        ):
            with self.subTest(message=message):
                output = self._filtered(message)

                self.assertNotIn("SECRET", output)
                self.assertIn("**REDACTED**", output)
        self.assertIn('"row_count": 5', self._filtered('< {"http_headers": {"a": {"b": "x"}}, "row_count": 5}'))
        accept = "> * Accept: application/json"
        self.assertIn(accept, self._filtered("> * Authorization: x\n" + accept))
        self.assertEqual(
            self._filtered('"external_link": "https://u:p@h:8443/p"'), '"external_link": "https://h:8443/**REDACTED**"'
        )

    def test_exception_text_of_a_record_is_checked(self):
        try:
            raise ValueError('boom "sas_token": "SECRET"')
        except ValueError:
            record = logging.getLogger("databricks.sdk").makeRecord(
                "databricks.sdk", logging.WARNING, __file__, 1, "skipping", None, sys.exc_info()
            )
        _SdkSecretsLogFilter().filter(record)

        formatted = logging.Formatter().format(record)
        self.assertIn("ValueError", formatted)
        self.assertNotIn("SECRET", formatted)

    def test_message_with_arguments_is_checked_after_formatting(self):
        output = self._filtered('< "external_link": "%s",\n<   "row_count": 1', (CLOUD_FETCH_URL_1[:60] + "... (40",))

        self.assertEqual(
            output, '< "external_link": "https://acct.blob.core.windows.net/**REDACTED**",\n<   "row_count": 1'
        )

    def test_message_that_cannot_be_formatted_is_replaced_and_does_not_raise(self):
        for message, args in (("two %s %s", ("one",)), ('"sas_token": "%s" %d', ("SECRET", "x")), (object(), ("a",))):
            with self.subTest(message=message):
                self.assertEqual(self._filtered(message, args), _SdkSecretsLogFilter.UNREADABLE)

    def test_sdk_records_are_known_by_their_source_file_whatever_the_logger_is_called(self):
        import databricks.sdk.config as sdk_module

        dump = sdk_debug_dump({"azure_user_delegation_sas": {"sas_token": "SECRET"}})
        for name in ("root", "sdk", "some.new.name"):
            with self.subTest(name=name):
                record = logging.LogRecord(name, logging.DEBUG, sdk_module.__file__, 1, dump, None, None)
                self.assertFalse(_SdkSecretsLogFilter().filter(record))
                record = logging.LogRecord(name, logging.WARNING, sdk_module.__file__, 1, dump, None, None)
                self.assertTrue(_SdkSecretsLogFilter().filter(record))
                self.assertNotIn("SECRET", record.getMessage())
        # the same text logged by any other file under another name is not the SDK's
        for path in (__file__, "relative/databricks/sdk/config.py", "", None):
            with self.subTest(path=path):
                record = logging.LogRecord("some.new.name", logging.DEBUG, path, 1, dump, None, None)
                self.assertTrue(_SdkSecretsLogFilter().filter(record))
                self.assertEqual(record.getMessage(), dump)
        record = logging.LogRecord("some.new.name", logging.DEBUG, __file__, 1, dump, None, None)
        del record.pathname
        self.assertTrue(_SdkSecretsLogFilter().filter(record))

    def test_other_messages_and_other_loggers_pass_untouched(self):
        plain = "GET /api/2.1/unity-catalog/tables/c.s.t\n< 200 OK"
        self.assertEqual(self._filtered(plain), plain)
        self.assertEqual(self._filtered('"sas_token": "SECRET"', name="urllib3"), '"sas_token": "SECRET"')

        for name in ("root", "databricksish"):
            record = logging.LogRecord(name, logging.INFO, __file__, 1, "bad %s %s", ("one",), None)
            self.assertTrue(_SdkSecretsLogFilter().filter(record))
            self.assertEqual((record.msg, record.args), ("bad %s %s", ("one",)))

    def test_workspace_client_puts_the_filter_on_the_sdk_logger_and_the_root_handlers(self):
        handler = logging.Handler()
        handler.emit = mock.MagicMock()
        logging.getLogger().addHandler(handler)
        self.addCleanup(logging.getLogger().removeHandler, handler)
        comp = make_component()

        with mock.patch("component.WorkspaceClient"):
            comp._get_workspace_client()
            comp._get_workspace_client()

        for target in (logging.getLogger("databricks.sdk"), handler):
            self.assertEqual(sum(isinstance(f, _SdkSecretsLogFilter) for f in target.filters), 1)

        # a logger the SDK may use tomorrow: its records reach the handlers without passing the filter of
        # `databricks.sdk`
        child = logging.getLogger("databricks.sdk.some.new.module")
        self.addCleanup(child.setLevel, child.level)
        child.setLevel(logging.DEBUG)
        child.debug(sdk_debug_dump({"azure_user_delegation_sas": {"sas_token": "sig=SECRET"}}))
        handler.emit.assert_not_called()

        child.warning(sdk_debug_dump({"azure_user_delegation_sas": {"sas_token": "sig=SECRET"}}))
        logged = handler.emit.call_args.args[0].getMessage()
        self.assertIn('"sas_token": "**REDACTED**"', logged)
        self.assertNotIn("SECRET", logged)


if __name__ == "__main__":
    # import sys;sys.argv = ['', 'Test.testName']
    unittest.main()
