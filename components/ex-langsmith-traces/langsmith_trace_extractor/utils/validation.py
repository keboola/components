"""Data validation utilities for trace extraction."""

import logging
from typing import Dict, Any


class DataValidator:
    """Handles data validation and quality checks for extracted trace data."""

    @staticmethod
    def validate_extraction(row: Dict[str, Any]) -> Dict[str, Any]:
        """Validate extracted data quality and add computed metrics.

        Args:
            row: Dictionary containing extracted trace data

        Returns:
            Enhanced row with validation results and computed metrics
        """
        try:
            run_id = row.get('run_id', 'unknown')

            # Tool validation
            tool_name = row.get('primary_tool_name', '')
            tool_category = row.get('tool_category', '')
            has_tool_input = bool(row.get('tool_input_summary', ''))
            has_tool_output = bool(row.get('tool_output_summary', ''))

            # Known MCP tools should have inputs
            mcp_tools = ['createDocument', 'updateDocument', 'get_table', 'query_data', 'list_tables']
            if tool_name in mcp_tools:
                if not has_tool_input:
                    logging.warning(f"MCP tool {tool_name} missing input data in run {run_id}")
                    row['data_quality_issues'] = row.get('data_quality_issues', '') + f"Missing {tool_name} input; "

            # Conversation validation
            message_count = row.get('message_count', 0)
            user_turns = row.get('user_turns', 0)
            assistant_turns = row.get('assistant_turns', 0)

            if message_count > 0 and user_turns == 0 and assistant_turns == 0:
                logging.warning(f"Run {run_id} has messages but no parsed conversation turns")
                row['data_quality_issues'] = row.get('data_quality_issues', '') + "Conversation parsing issue; "

            # Token validation
            total_tokens = row.get('total_tokens', 0)
            duration_seconds = row.get('duration_seconds', 0)
            if total_tokens > 0 and duration_seconds > 0:
                row['tokens_per_second'] = round(total_tokens / duration_seconds, 2)
            else:
                row['tokens_per_second'] = 0

            # Feedback validation
            feedback_count = row.get('feedback_count', 0)
            has_evaluator_scores = row.get('has_evaluator_scores', False)

            if feedback_count > 0 and not has_evaluator_scores:
                logging.info(f"Run {run_id} has feedback but no evaluator scores - feedback may be comments only")

            # Clean up quality issues field
            if 'data_quality_issues' in row and not row['data_quality_issues'].strip():
                del row['data_quality_issues']

            return row

        except Exception as e:
            logging.error(f"Error validating row for run {row.get('run_id', 'unknown')}: {e}")
            row['validation_error'] = str(e)
            return row