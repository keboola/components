"""Main LangSmith trace extraction functionality."""

import csv
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any

from keboola.component import CommonInterface
from keboola.component.dao import BaseType, ColumnDefinition
from langsmith import Client

from ..utils.rate_limiter import RateLimiter
from ..extractors.feedback import FeedbackExtractor
from ..extractors.tools import ToolCallExtractor
from ..extractors.conversation import ConversationExtractor
from ..extractors.messages import MessageExtractor
from ..extractors.metadata import MetadataExtractor
from ..converters.table_converter import TableConverter


class LangSmithTraceExtractor:
    """Main class for extracting traces from LangSmith projects and outputting them to Keboola tables."""

    def __init__(self, ci: CommonInterface):
        """Initialize the trace extractor.

        Args:
            ci: Keboola CommonInterface instance
        """
        self.ci = ci
        self.parameters = ci.configuration.parameters

        api_key = self.parameters.get("#langchain_api_key")
        if not api_key:
            raise ValueError("LangChain API key not provided")

        self.debug = self.parameters.get("debug", False)
        self.client = Client(api_key=api_key)

        # Initialize rate limiter
        self.rate_limiter = RateLimiter(
            base_delay=self.parameters.get("base_delay_seconds", 5.0),
            max_retries=self.parameters.get("max_retries", 8),
            backoff_multiplier=self.parameters.get("backoff_multiplier", 2.5),
            max_delay=self.parameters.get("max_delay_seconds", 120.0),
            debug=self.debug
        )

        # Initialize all extractors
        self.feedback_extractor = FeedbackExtractor(self.client, self.debug)
        self.tool_extractor = ToolCallExtractor(self.debug)
        self.conversation_extractor = ConversationExtractor(self.debug)
        self.message_extractor = MessageExtractor(self.debug)
        self.metadata_extractor = MetadataExtractor(self.debug)

        # Initialize table converter
        self.table_converter = TableConverter(
            self.feedback_extractor,
            self.tool_extractor,
            self.conversation_extractor,
            self.message_extractor,
            self.metadata_extractor,
            self.debug
        )

        logging.info(f"Debug mode: {self.debug}")

    def get_traces_from_project(self, project_name: str, days_back: int, limit: int) -> List[Any]:
        """Get traces from the specified LangSmith project with rate limiting.

        Args:
            project_name: Name of the LangSmith project
            days_back: Number of days back to query
            limit: Maximum number of runs to retrieve

        Returns:
            List of LangSmith run objects
        """
        end_time = datetime.now()
        start_time = end_time - timedelta(days=days_back)

        def _list_runs_request():
            return list(self.client.list_runs(
                project_name=project_name,
                start_time=start_time,
                end_time=end_time,
                limit=limit
            ))

        try:
            # Try single request first with rate limiting
            logging.info(f"Fetching traces from project '{project_name}' (limit: {limit})")
            runs = self.rate_limiter.execute_request(_list_runs_request)

            if len(runs) >= limit or len(runs) < 50:  # Lower threshold to trigger chunked approach
                logging.info(f"Retrieved {len(runs)} runs from project '{project_name}'")
                return runs

            # Fallback to time-chunked approach if needed
            logging.info(f"Using time-chunked approach for project '{project_name}'")
            collected_runs = []
            seen_ids = set()
            time_chunks = 10
            chunk_duration = (end_time - start_time) / time_chunks

            for i in range(time_chunks):
                if len(collected_runs) >= limit:
                    break

                chunk_start = start_time + (chunk_duration * i)
                chunk_end = start_time + (chunk_duration * (i + 1))

                def _chunk_request():
                    return list(self.client.list_runs(
                        project_name=project_name,
                        start_time=chunk_start,
                        end_time=chunk_end,
                        limit=50  # Reduced chunk size for gentler API usage
                    ))

                try:
                    logging.info(f"Fetching chunk {i+1}/{time_chunks} from project '{project_name}'")

                    # Add small delay between chunks
                    if i > 0:  # Skip delay for first chunk
                        time.sleep(3.0)
                        logging.info("⏳ Added 3s delay between chunks")

                    chunk_runs = self.rate_limiter.execute_request(_chunk_request)

                    new_runs = [run for run in chunk_runs if str(run.id) not in seen_ids]
                    collected_runs.extend(new_runs)
                    seen_ids.update(str(run.id) for run in new_runs)

                    logging.info(f"Chunk {i+1}: got {len(chunk_runs)} runs, {len(new_runs)} new, total: {len(collected_runs)}")

                except Exception as e:
                    logging.warning(f"Error fetching chunk {i+1} from project '{project_name}': {e}")
                    continue

            final_runs = collected_runs[:limit]
            logging.info(f"Retrieved {len(final_runs)} runs total from project '{project_name}'")
            return final_runs

        except Exception as e:
            logging.error(f"Error fetching runs from {project_name}: {e}")
            return []

    def extract_and_save_traces(self):
        """Extract traces and save them to Keboola output tables with rate limiting.

        Returns:
            Number of successfully extracted rows
        """
        project_names = self.parameters.get("project_names", [])

        if not project_names:
            single_project = self.parameters.get("project_name", "read-only-chat")
            project_names = [single_project]

        days_back = self.parameters.get("days_back", 7)
        limit_per_project = self.parameters.get("limit_per_project", self.parameters.get("limit", 50))

        # Log comprehensive configuration
        logging.error(f"=== LANGSMITH EXTRACTION CONFIGURATION ===")
        logging.error(f"Projects to extract: {project_names}")
        logging.error(f"Days back: {days_back}")
        logging.error(f"Limit per project: {limit_per_project}")
        logging.error(f"Effective limit (what we'll use): {limit_per_project}")
        logging.error(f"Expected total runs: up to {limit_per_project * len(project_names)}")
        logging.error(f"Debug mode: {self.debug}")

        # Double-check the parameters are what you set
        logging.error(f"🔍 PARAMETER VERIFICATION:")
        logging.error(f"   Raw parameters from config: {dict(self.parameters)}")

        logging.error(f"=== STARTING EXTRACTION ===")

        total_successful_rows = 0

        # Streamlined schema focused on essential data with computed fields
        schema = self._get_table_schema()

        table_destination = "out.c-langsmith-dev.feedback_test"
        out_table = self.ci.create_out_table_definition(
            name="langsmith_traces.csv",
            destination=table_destination,
            schema=schema,
            incremental=False,  # Temporarily disable incremental to see current run data
            has_header=True
        )

        # Collect all column names from the first batch to handle dynamic evaluator columns
        all_columns = set(schema.keys())
        all_run_data = []  # Store all rows to process schema detection and data in one pass

        # Use the actual user-specified limit
        effective_limit = limit_per_project

        logging.info(f"🎯 TRACE-BASED FEEDBACK EXTRACTION: Using limit of {effective_limit} per project")
        logging.info(f"🔍 Will extract unique trace IDs and get feedback for traces (not individual runs)")

        # FORCE TEST: Test feedback extraction on user-confirmed TRACE ID directly
        user_confirmed_trace_id = "00000000-0000-0000-0009-fb092e95d3b0"  # This is a TRACE ID, not run ID
        logging.info(f"🧪 DIRECT FEEDBACK TEST on user-confirmed TRACE ID: {user_confirmed_trace_id}")

        try:
            # Test feedback extraction directly using trace ID as run ID (confirmed working)
            test_feedback = self.feedback_extractor.get_feedback_for_run(user_confirmed_trace_id)
            test_scores, test_metadata = self.feedback_extractor.extract_evaluator_scores(test_feedback)

            logging.info(f"🧪 DIRECT TEST RESULTS: feedback_count={len(test_feedback)}, scores_count={len(test_scores)}")

            if len(test_feedback) > 0 and len(test_scores) > 0:
                logging.info(f"✅ DIRECT TEST SUCCESSFUL - feedback extraction is working!")
                logging.info(f"   Sample scores: {list(test_scores.keys())[:5]}")

                # Create a minimal row with the working feedback data
                direct_test_row = {
                    "run_id": user_confirmed_trace_id,  # Using trace ID as run ID (confirmed working)
                    "run_name": "USER_CONFIRMED_TRACE",
                    "project_name": "USER_CONFIRMED_TEST",
                    "start_time": "",
                    "end_time": "",
                    "duration_seconds": 0.0,
                    "status": "success",
                    "feedback_count": len(test_feedback),
                    "has_evaluator_scores": len(test_scores) > 0,
                }

                # Add all the evaluator score columns
                direct_test_row.update(test_scores)

                all_run_data.append(direct_test_row)
                all_columns.update(direct_test_row.keys())

                logging.info(f"✅ ADDED DIRECT TEST ROW with {len(test_scores)} evaluator columns")
            else:
                logging.error(f"🔴 DIRECT TEST FAILED: No feedback/scores extracted")

        except Exception as e:
            logging.error(f"🔴 DIRECT TEST ERROR: {e}")
            import traceback
            logging.error(f"Full traceback: {traceback.format_exc()}")

        # Process each project
        for project_name in project_names:
            project_data = self._process_project(project_name, days_back, effective_limit, all_columns)
            all_run_data.extend(project_data['runs'])
            all_columns.update(project_data['columns'])

        logging.info(f"Total runs processed across all projects: {len(all_run_data)}")

        # Write results
        total_successful_rows = self._write_results(all_run_data, all_columns, schema, out_table)

        # Log final statistics
        logging.info(f"=== EXTRACTION COMPLETE ===")
        logging.info(f"Total rows extracted: {total_successful_rows}")
        logging.info(f"Projects processed: {len(project_names)}")
        logging.info(f"Final table columns: {len(schema)}")

        return total_successful_rows

    def _get_table_schema(self) -> Dict[str, ColumnDefinition]:
        """Get the table schema definition.

        Returns:
            Dictionary mapping column names to ColumnDefinition objects
        """
        return {
            # Core identifiers
            "run_id": ColumnDefinition(data_types=BaseType.string(), primary_key=True),
            "trace_id": ColumnDefinition(data_types=BaseType.string()),
            "thread_id": ColumnDefinition(data_types=BaseType.string()),
            "parent_run_id": ColumnDefinition(data_types=BaseType.string()),
            "session_id": ColumnDefinition(data_types=BaseType.string()),

            # Basic run info
            "run_name": ColumnDefinition(data_types=BaseType.string()),
            "project_name": ColumnDefinition(data_types=BaseType.string()),
            "run_type": ColumnDefinition(data_types=BaseType.string()),
            "status": ColumnDefinition(data_types=BaseType.string()),

            # Timing
            "start_time": ColumnDefinition(data_types=BaseType.string()),
            "end_time": ColumnDefinition(data_types=BaseType.string()),
            "duration_seconds": ColumnDefinition(data_types=BaseType.float()),

            # Tool information (NEW: streamlined approach)
            "primary_tool_name": ColumnDefinition(data_types=BaseType.string()),  # Main tool used
            "tool_category": ColumnDefinition(data_types=BaseType.string()),      # mcp, artifact, message_based
            "tool_count": ColumnDefinition(data_types=BaseType.integer()),        # Total tools called
            "has_mcp_tools": ColumnDefinition(data_types=BaseType.boolean()),     # Contains MCP tools
            "tool_input_summary": ColumnDefinition(data_types=BaseType.string()), # Key inputs summary
            "tool_output_summary": ColumnDefinition(data_types=BaseType.string()), # Key outputs summary
            "tool_success": ColumnDefinition(data_types=BaseType.boolean()),      # Tool execution success

            # Conversation metrics (computed)
            "conversation_length": ColumnDefinition(data_types=BaseType.integer()), # Total characters
            "message_count": ColumnDefinition(data_types=BaseType.integer()),       # Total messages
            "user_turns": ColumnDefinition(data_types=BaseType.integer()),          # User message count
            "assistant_turns": ColumnDefinition(data_types=BaseType.integer()),     # Assistant responses
            "has_system_prompt": ColumnDefinition(data_types=BaseType.boolean()),
            "has_errors": ColumnDefinition(data_types=BaseType.boolean()),

            # Tokens and performance
            "total_tokens": ColumnDefinition(data_types=BaseType.integer()),
            "prompt_tokens": ColumnDefinition(data_types=BaseType.integer()),
            "completion_tokens": ColumnDefinition(data_types=BaseType.integer()),
            "tokens_per_second": ColumnDefinition(data_types=BaseType.float()),     # Computed performance metric

            # Feedback summary (streamlined)
            "feedback_count": ColumnDefinition(data_types=BaseType.integer()),
            "has_evaluator_scores": ColumnDefinition(data_types=BaseType.boolean()),
            "feedback_score_avg": ColumnDefinition(data_types=BaseType.float()),    # Average of numeric scores
            "feedback_categories": ColumnDefinition(data_types=BaseType.string()),  # Comma-separated evaluator keys

            # Essential content (reduced size)
            "system_prompt": ColumnDefinition(data_types=BaseType.string()),        # Keep for analysis
            "output_content": ColumnDefinition(data_types=BaseType.string()),       # Keep for results
            "error": ColumnDefinition(data_types=BaseType.string()),                # Error messages only

            # Execution context
            "execution_order": ColumnDefinition(data_types=BaseType.integer()),
            "runs_in_trace": ColumnDefinition(data_types=BaseType.integer()),       # Context size

            # Metadata essentials
            "imported_at": ColumnDefinition(data_types=BaseType.timestamp()),

            # Debug data (minimal JSON for troubleshooting)
            "debug_raw_messages": ColumnDefinition(data_types=BaseType.string()),   # Only for debug mode
        }

    def _process_project(self, project_name: str, days_back: int, effective_limit: int, all_columns: set) -> Dict:
        """Process a single project and extract trace data.

        Args:
            project_name: Name of the project to process
            days_back: Number of days back to query
            effective_limit: Limit per project
            all_columns: Set of all columns seen so far

        Returns:
            Dictionary with 'runs' and 'columns' keys
        """
        logging.info(f"🎯 FETCHING RUNS: Processing project '{project_name}' with limit {effective_limit}, days_back {days_back}")

        # Add extra delay between projects to avoid overwhelming the API
        time.sleep(10.0)  # 10 second delay between projects
        logging.info(f"⏳ Added 10s delay before fetching from '{project_name}'")

        runs = self.get_traces_from_project(project_name, days_back, effective_limit)

        if not runs:
            logging.warning(f"❌ No runs found for project '{project_name}'")
            return {'runs': [], 'columns': set()}

        logging.info(f"✅ FETCHED RUNS: Got {len(runs)} runs from '{project_name}' (requested limit: {effective_limit})")

        if len(runs) < effective_limit:
            logging.warning(f"⚠️  Got fewer runs than requested: {len(runs)} < {effective_limit}. "
                          f"This project may have fewer runs in the time period.")

        logging.info(f"🔍 Processing {len(runs)} runs from project '{project_name}'")

        # Step 1: Extract unique trace IDs from runs
        trace_to_runs = {}  # trace_id -> list of runs
        unique_trace_ids = set()
        runs_with_trace_id = 0
        runs_without_trace_id = 0

        for run in runs:
            run_id = str(getattr(run, 'id', 'unknown'))
            trace_id = getattr(run, 'trace_id', None)

            if trace_id:
                runs_with_trace_id += 1
                trace_id_str = str(trace_id)
                unique_trace_ids.add(trace_id_str)

                if trace_id_str not in trace_to_runs:
                    trace_to_runs[trace_id_str] = []
                trace_to_runs[trace_id_str].append(run)

                logging.debug(f"  Run {run_id} belongs to trace {trace_id_str}")
            else:
                runs_without_trace_id += 1
                logging.warning(f"  Run {run_id} has no trace_id - will try run_id for feedback")
                # Fallback: treat run_id as potential trace_id
                unique_trace_ids.add(run_id)
                trace_to_runs[run_id] = [run]

        logging.info(f"📊 TRACE ANALYSIS: {len(runs)} total runs → {runs_with_trace_id} with trace_id, "
                    f"{runs_without_trace_id} without trace_id → {len(unique_trace_ids)} unique traces")

        # Show trace distribution
        multi_run_traces = 0
        single_run_traces = 0
        total_runs_in_multi_traces = 0

        for trace_id, runs_list in trace_to_runs.items():
            if len(runs_list) > 1:
                multi_run_traces += 1
                total_runs_in_multi_traces += len(runs_list)
            else:
                single_run_traces += 1

        logging.info(f"📈 TRACE DISTRIBUTION: {multi_run_traces} traces have multiple runs "
                    f"({total_runs_in_multi_traces} total runs), {single_run_traces} traces have single run")
        logging.info(f"🎯 EXPECTED OUTPUT: {len(runs)} rows (one per run, regardless of trace grouping)")

        # Step 2: Get feedback for each unique trace
        trace_feedback_cache = {}

        for trace_id in unique_trace_ids:
            logging.info(f"🔍 Getting feedback for trace: {trace_id}")
            trace_feedback = self.feedback_extractor.get_feedback_for_run(trace_id)  # Works for trace IDs too
            trace_scores, trace_metadata = self.feedback_extractor.extract_evaluator_scores(trace_feedback)

            trace_feedback_cache[trace_id] = {
                'feedback_data': trace_feedback,
                'scores': trace_scores,
                'metadata': trace_metadata
            }

            if len(trace_feedback) > 0:
                logging.info(f"✅ TRACE HAS FEEDBACK: {trace_id} - {len(trace_feedback)} items, {len(trace_scores)} score columns")
            else:
                logging.info(f"   No feedback: trace {trace_id}")

        # Step 3: Create rows for EACH RUN but using trace feedback data
        total_runs_processed = 0
        runs_with_feedback = 0
        rows_created = 0
        rows_failed = 0
        project_run_data = []

        logging.info(f"🔄 CREATING ROWS: Processing {len(trace_to_runs)} traces for row creation...")

        for trace_count, (trace_id, runs_in_trace) in enumerate(trace_to_runs.items(), 1):
            trace_info = trace_feedback_cache[trace_id]

            if trace_count <= 3 or len(runs_in_trace) > 1:  # Log first few traces and multi-run traces
                logging.info(f"  Processing trace {trace_count}/{len(trace_to_runs)}: {trace_id} - {len(runs_in_trace)} runs")

            # Create a row for EACH run in this trace (not just one per trace)
            for i, run in enumerate(runs_in_trace):
                try:
                    row = self.table_converter.convert_run_to_table_row_with_trace_feedback(
                        run, trace_id, trace_info, project_name, len(runs_in_trace)
                    )

                    if row:
                        project_run_data.append(row)
                        all_columns.update(row.keys())
                        total_runs_processed += 1
                        rows_created += 1

                        feedback_count = row.get('feedback_count', 0)
                        has_scores = row.get('has_evaluator_scores', False)

                        if has_scores or feedback_count > 0:
                            runs_with_feedback += 1
                            if i == 0:  # Only log once per trace to avoid spam
                                logging.info(f"    ✅ TRACE HAS FEEDBACK: {trace_id} - {feedback_count} items, "
                                           f"{len(trace_info['scores'])} score columns - applying to {len(runs_in_trace)} runs")
                    else:
                        rows_failed += 1
                        logging.error(f"    ❌ Failed to create row for run {getattr(run, 'id', 'unknown')} in trace {trace_id}")

                except Exception as e:
                    rows_failed += 1
                    logging.error(f"    🔴 Exception creating row for run {getattr(run, 'id', 'unknown')}: {e}")

        logging.info(f"📊 PROJECT SUMMARY: {total_runs_processed} runs processed, {runs_with_feedback} runs have trace feedback")
        logging.info(f"📈 ROW CREATION: {rows_created} rows created, {rows_failed} rows failed")

        if rows_failed > 0:
            logging.error(f"⚠️  {rows_failed} rows failed to create - this may explain missing data!")

        return {'runs': project_run_data, 'columns': all_columns}

    def _write_results(self, all_run_data: List[Dict], all_columns: set, schema: Dict, out_table) -> int:
        """Write results to the output table.

        Args:
            all_run_data: List of row dictionaries
            all_columns: Set of all columns
            schema: Table schema
            out_table: Output table definition

        Returns:
            Number of successfully written rows
        """
        # Count runs with feedback
        runs_with_feedback = sum(1 for row in all_run_data if row.get('feedback_count', 0) > 0)
        runs_with_scores = sum(1 for row in all_run_data if row.get('has_evaluator_scores', False))

        logging.info(f"📊 FEEDBACK SUMMARY: {runs_with_feedback} runs have feedback, {runs_with_scores} runs have evaluator scores")

        # Add any new evaluator score columns to schema
        for col_name in all_columns:
            if col_name not in schema:
                if col_name.startswith('eval_score_'):
                    schema[col_name] = ColumnDefinition(data_types=BaseType.float())
                elif col_name.startswith('eval_value_'):
                    schema[col_name] = ColumnDefinition(data_types=BaseType.string())
                elif col_name.startswith('eval_correction_'):
                    schema[col_name] = ColumnDefinition(data_types=BaseType.string())

        logging.info(f"Writing traces to table with {len(schema)} columns")

        total_successful_rows = 0
        with open(out_table.full_path, "w+", newline="", encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(schema.keys()))
            writer.writeheader()

            # Write all processed data
            for i, row in enumerate(all_run_data):
                try:
                    # Ensure all columns are present
                    complete_row = {col: row.get(col, None) for col in schema.keys()}
                    writer.writerow(complete_row)
                    total_successful_rows += 1

                    # Progress logging every 25 rows
                    if total_successful_rows % 25 == 0:
                        logging.info(f"Processed {total_successful_rows} rows so far...")

                except Exception as e:
                    logging.error(f"Error writing row {i}: {e}")

        self.ci.write_manifest(out_table)
        return total_successful_rows