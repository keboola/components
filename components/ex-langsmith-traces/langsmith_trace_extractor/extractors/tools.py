"""Tool call and result extraction functionality for LangSmith traces."""

import logging
from typing import Dict, List, Any


class ToolCallExtractor:
    """Handles extraction of tool calls and results from LangSmith runs."""

    def __init__(self, debug: bool = False):
        """Initialize the tool call extractor.

        Args:
            debug: Enable debug logging
        """
        self.debug = debug

    def extract_tool_calls_detailed(self, run) -> List[Dict[str, Any]]:
        """Extract detailed tool call information from a run, including MCP/artifact tools.

        Args:
            run: LangSmith run object

        Returns:
            List of detailed tool call information
        """
        tool_calls = []

        try:
            # First check for MCP/artifact tools based on run name and structure
            run_name = getattr(run, 'name', '')
            run_type = getattr(run, 'run_type', '')

            # Known MCP/artifact tool patterns
            mcp_tools = ['createDocument', 'updateDocument', 'get_table', 'get_project_info', 'list_tables',
                        'list_buckets', 'query_data', 'get_column', 'describe_table']
            artifact_tools = ['createDocument', 'updateDocument']

            if run_name in mcp_tools or run_type == 'tool':
                inputs = getattr(run, 'inputs', {})
                outputs = getattr(run, 'outputs', {})

                # Extract tool category
                tool_category = 'mcp' if run_name in mcp_tools else 'unknown'
                if run_name in artifact_tools:
                    tool_category = 'artifact'

                tool_call = {
                    'tool_name': run_name,
                    'tool_call_id': str(getattr(run, 'id', '')),
                    'input': inputs,
                    'output': outputs,
                    'tool_category': tool_category,
                    'extraction_method': 'run_based',
                    'path': 'run.inputs_outputs',
                    'is_mcp_tool': True,
                    # Add summary fields for efficiency
                    'input_summary': self._summarize_tool_input(inputs, run_name),
                    'output_summary': self._summarize_tool_output(outputs, run_name)
                }
                tool_calls.append(tool_call)

                if self.debug:
                    logging.info(f"Extracted MCP tool: {run_name} (category: {tool_category}) from run {getattr(run, 'id', 'unknown')}")

            # Then check for message-based tool calls (existing logic)
            def find_tool_calls_recursive(data, path=""):
                found_calls = []
                if isinstance(data, dict):
                    # Check for messages array
                    if 'messages' in data and isinstance(data['messages'], list):
                        for i, msg in enumerate(data['messages']):
                            if isinstance(msg, dict):
                                # Look for tool calls in content array (Anthropic format)
                                if 'content' in msg and isinstance(msg['content'], list):
                                    for j, content_item in enumerate(msg['content']):
                                        if isinstance(content_item, dict):
                                            if content_item.get('type') == 'tool-call':
                                                tool_call = {
                                                    'tool_name': content_item.get('toolName'),
                                                    'tool_call_id': content_item.get('toolCallId'),
                                                    'input': content_item.get('input', {}),
                                                    'tool_category': 'message_based',
                                                    'extraction_method': 'message_based',
                                                    'message_index': i,
                                                    'content_index': j,
                                                    'path': f"{path}.messages[{i}].content[{j}]",
                                                    'is_mcp_tool': False,
                                                    'input_summary': str(content_item.get('input', {}))[:200],
                                                    'output_summary': ''  # Results extracted separately
                                                }
                                                found_calls.append(tool_call)

                elif isinstance(data, list):
                    for i, item in enumerate(data):
                        found_calls.extend(find_tool_calls_recursive(item, f"{path}[{i}]" if path else f"[{i}]"))

                return found_calls

            # Search in all run fields for message-based tools
            for field in ['inputs', 'outputs', 'extra']:
                data = getattr(run, field, {})
                if data:
                    field_calls = find_tool_calls_recursive(data, field)
                    tool_calls.extend(field_calls)

        except Exception as e:
            if self.debug:
                logging.warning(f"Error extracting detailed tool calls from run {getattr(run, 'id', 'unknown')}: {e}")

        return tool_calls

    def extract_tool_results_detailed(self, run) -> List[Dict[str, Any]]:
        """Extract detailed tool result information from a run.

        Args:
            run: LangSmith run object

        Returns:
            List of detailed tool result information
        """
        tool_results = []

        try:
            def find_tool_results_recursive(data, path=""):
                found_results = []
                if isinstance(data, dict):
                    if 'messages' in data and isinstance(data['messages'], list):
                        for i, msg in enumerate(data['messages']):
                            if isinstance(msg, dict) and msg.get('role') == 'tool':
                                # Look for tool results in content array
                                if 'content' in msg and isinstance(msg['content'], list):
                                    for j, content_item in enumerate(msg['content']):
                                        if isinstance(content_item, dict) and content_item.get('type') == 'tool-result':
                                            result = {
                                                'tool_call_id': content_item.get('toolCallId'),
                                                'tool_name': content_item.get('toolName'),
                                                'output': content_item.get('output', {}),
                                                'message_index': i,
                                                'content_index': j,
                                                'path': f"{path}.messages[{i}].content[{j}]",
                                                'is_error': content_item.get('output', {}).get('value', {}).get('isError', False)
                                            }
                                            found_results.append(result)

                elif isinstance(data, list):
                    for i, item in enumerate(data):
                        found_results.extend(find_tool_results_recursive(item, f"{path}[{i}]" if path else f"[{i}]"))

                return found_results

            # Search in all run fields
            for field in ['inputs', 'outputs', 'extra']:
                data = getattr(run, field, {})
                if data:
                    field_results = find_tool_results_recursive(data, field)
                    tool_results.extend(field_results)

        except Exception as e:
            if self.debug:
                logging.warning(f"Error extracting detailed tool results from run {getattr(run, 'id', 'unknown')}: {e}")

        return tool_results

    def _summarize_tool_input(self, inputs: dict, tool_name: str) -> str:
        """Create a concise summary of tool inputs.

        Args:
            inputs: Tool input data
            tool_name: Name of the tool

        Returns:
            Concise summary string
        """
        if not inputs:
            return ""

        try:
            # Tool-specific summarization
            if tool_name == 'createDocument':
                title = inputs.get('title', '')
                kind = inputs.get('kind', '')
                return f"Create {kind} document: {title}"
            elif tool_name == 'query_data':
                return f"SQL Query: {str(inputs.get('sql', ''))[:100]}..."
            elif tool_name == 'get_table':
                return f"Get table: {inputs.get('table_id', '')}"
            elif tool_name == 'list_tables':
                bucket = inputs.get('bucket_id', '')
                return f"List tables in bucket: {bucket}" if bucket else "List all tables"
            else:
                # Generic summary
                key_fields = ['sql', 'table_id', 'bucket_id', 'title', 'query', 'name']
                summary_parts = []
                for field in key_fields:
                    if field in inputs:
                        value = str(inputs[field])[:50]
                        summary_parts.append(f"{field}:{value}")
                return "; ".join(summary_parts[:3])  # Limit to 3 key fields
        except Exception:
            return str(inputs)[:100]

    def _summarize_tool_output(self, outputs: dict, tool_name: str) -> str:
        """Create a concise summary of tool outputs.

        Args:
            outputs: Tool output data
            tool_name: Name of the tool

        Returns:
            Concise summary string
        """
        if not outputs:
            return ""

        try:
            if tool_name == 'createDocument':
                return f"Created document ID: {outputs.get('id', '')}"
            elif tool_name == 'query_data':
                rows = outputs.get('rows', [])
                return f"Query returned {len(rows)} rows"
            elif tool_name == 'get_table':
                columns = outputs.get('columns', [])
                return f"Table has {len(columns)} columns"
            elif tool_name == 'list_tables':
                tables = outputs.get('tables', [])
                return f"Found {len(tables)} tables"
            else:
                # Generic summary
                if 'error' in outputs:
                    return f"Error: {str(outputs['error'])[:100]}"
                elif 'result' in outputs:
                    return str(outputs['result'])[:100]
                else:
                    return str(outputs)[:100]
        except Exception:
            return str(outputs)[:100]