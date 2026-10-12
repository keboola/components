"""Table conversion functionality for LangSmith traces."""

import logging
from datetime import datetime
from typing import Dict, List, Any, Optional

from ..utils.json_utils import SafeJSONHandler
from ..utils.validation import DataValidator
from ..extractors.feedback import FeedbackExtractor
from ..extractors.tools import ToolCallExtractor
from ..extractors.conversation import ConversationExtractor
from ..extractors.messages import MessageExtractor
from ..extractors.metadata import MetadataExtractor


class TableConverter:
    """Handles conversion of LangSmith runs to table row format."""

    def __init__(self, feedback_extractor: FeedbackExtractor, tool_extractor: ToolCallExtractor,
                 conversation_extractor: ConversationExtractor, message_extractor: MessageExtractor,
                 metadata_extractor: MetadataExtractor, debug: bool = False):
        """Initialize the table converter.

        Args:
            feedback_extractor: Feedback extraction handler
            tool_extractor: Tool call extraction handler
            conversation_extractor: Conversation analysis handler
            message_extractor: Message extraction handler
            metadata_extractor: Metadata extraction handler
            debug: Enable debug logging
        """
        self.feedback_extractor = feedback_extractor
        self.tool_extractor = tool_extractor
        self.conversation_extractor = conversation_extractor
        self.message_extractor = message_extractor
        self.metadata_extractor = metadata_extractor
        self.debug = debug

    def extract_conversation_parts(self, inputs):
        """Extract and separate conversation components (legacy method for backwards compatibility).

        Args:
            inputs: Input data from run

        Returns:
            Tuple of (system_prompt, user_messages, assistant_messages, tool_calls)
        """
        system_prompt = ""
        user_messages = []
        assistant_messages = []
        tool_calls = []

        try:
            if inputs and isinstance(inputs, dict) and 'input' in inputs:
                conversation = inputs['input']
                if isinstance(conversation, list):
                    for message in conversation:
                        if not isinstance(message, dict):
                            continue

                        role = message.get('role', '')
                        content = message.get('content', '')

                        if role == 'system':
                            if isinstance(content, str):
                                system_prompt = content
                            elif isinstance(content, list) and content:
                                text_parts = [item.get('text', '') for item in content
                                            if isinstance(item, dict) and item.get('type') == 'text']
                                system_prompt = ' '.join(text_parts)

                        elif role == 'user':
                            user_messages.append({
                                'content': content,
                                'timestamp': message.get('timestamp', ''),
                                'name': message.get('name', '')
                            })

                        elif role == 'assistant':
                            if isinstance(content, list):
                                regular_content = []
                                message_tool_calls = []

                                for item in content:
                                    if isinstance(item, dict):
                                        if item.get('type') == 'tool-call':
                                            message_tool_calls.append(item)
                                        else:
                                            regular_content.append(item)

                                tool_calls.extend(message_tool_calls)
                                assistant_messages.append({
                                    'content': regular_content,
                                    'timestamp': message.get('timestamp', ''),
                                    'tool_call_count': len(message_tool_calls)
                                })
                            else:
                                assistant_messages.append({
                                    'content': content,
                                    'timestamp': message.get('timestamp', ''),
                                    'tool_call_count': 0
                                })
        except Exception:
            pass

        return system_prompt, user_messages, assistant_messages, tool_calls

    def convert_run_to_table_row_with_trace_feedback(self, run, trace_id: str, trace_info: Dict,
                                                   project_name: str, runs_in_trace: int) -> Dict[str, Any]:
        """Convert a LangSmith run to a streamlined table row format with trace feedback data.

        Args:
            run: LangSmith run object
            trace_id: Trace ID
            trace_info: Trace information
            project_name: Project name
            runs_in_trace: Number of runs in trace

        Returns:
            Dictionary representing table row
        """
        def safe_get_attr(obj, attr, default=None):
            try:
                return getattr(obj, attr, default)
            except Exception:
                return default

        try:
            run_id = str(safe_get_attr(run, 'id', f'unknown'))

            # Get comprehensive feedback data and evaluator scores
            feedback_data = self.feedback_extractor.get_feedback_for_run(run_id)
            evaluator_scores, evaluator_metadata = self.feedback_extractor.extract_evaluator_scores(feedback_data)

            # Extract detailed tool calls and results
            detailed_tool_calls = self.tool_extractor.extract_tool_calls_detailed(run)
            detailed_tool_results = self.tool_extractor.extract_tool_results_detailed(run)

            # Perform conversation analysis
            conversation_analysis = self.conversation_extractor.extract_conversation_analysis(run)

            # Extract extended metadata (including thread_id)
            extended_metadata = self.metadata_extractor.extract_extended_metadata(run)

            # Extract basic data
            inputs = safe_get_attr(run, 'inputs')
            outputs = safe_get_attr(run, 'outputs')

            # Extract raw messages
            raw_messages = self.message_extractor.extract_raw_messages(inputs)

            # Extract legacy conversation parts
            system_prompt, user_messages, assistant_messages, legacy_tool_calls = self.extract_conversation_parts(inputs)

            # Calculate timing
            start_time = safe_get_attr(run, 'start_time')
            end_time = safe_get_attr(run, 'end_time')
            duration_seconds = 0.0

            if start_time and end_time:
                try:
                    duration = end_time - start_time
                    duration_seconds = duration.total_seconds()
                except:
                    pass

            # Compute tool metrics
            primary_tool = detailed_tool_calls[0]['tool_name'] if detailed_tool_calls else safe_get_attr(run, 'name', '')
            tool_category = detailed_tool_calls[0]['tool_category'] if detailed_tool_calls else 'none'
            has_mcp_tools = any(tc.get('is_mcp_tool', False) for tc in detailed_tool_calls)
            tool_input_summary = detailed_tool_calls[0]['input_summary'] if detailed_tool_calls else ''
            tool_output_summary = detailed_tool_calls[0]['output_summary'] if detailed_tool_calls else ''
            tool_success = safe_get_attr(run, 'status') == 'success'

            # Compute conversation metrics
            conversation_length = conversation_analysis.get('total_characters', 0)
            message_count = conversation_analysis.get('total_messages', 0)
            user_turns = conversation_analysis.get('user_messages', 0)
            assistant_turns = conversation_analysis.get('assistant_messages', 0)
            has_errors = conversation_analysis.get('has_errors', False)

            # Compute feedback metrics
            feedback_score_avg = 0.0
            feedback_categories = []
            if evaluator_scores:
                numeric_scores = [v for k, v in evaluator_scores.items() if k.startswith('eval_score_') and isinstance(v, (int, float))]
                feedback_score_avg = sum(numeric_scores) / len(numeric_scores) if numeric_scores else 0.0
                feedback_categories = [k.replace('eval_score_', '').replace('eval_value_', '') for k in evaluator_scores.keys() if k.startswith('eval_')]

            # Get output content
            output_content = ""
            if outputs and isinstance(outputs, dict):
                output_content = str(outputs.get('output', outputs.get('content', '')))

            # Streamlined row data
            row = {
                # Core identifiers
                "run_id": run_id,
                "trace_id": trace_id,
                "thread_id": extended_metadata.get('thread_id'),
                "parent_run_id": str(safe_get_attr(run, 'parent_run_id', '')),
                "session_id": str(safe_get_attr(run, 'session_id', '')),

                # Basic run info
                "run_name": safe_get_attr(run, 'name', ''),
                "project_name": project_name,
                "run_type": safe_get_attr(run, 'run_type', ''),
                "status": safe_get_attr(run, 'status', ''),

                # Timing
                "start_time": str(start_time) if start_time else '',
                "end_time": str(end_time) if end_time else '',
                "duration_seconds": duration_seconds,

                # Content summaries
                "input_summary": str(inputs)[:500] if inputs else '',
                "output_summary": output_content[:500],
                "system_prompt_summary": system_prompt[:200] if system_prompt else '',

                # Tool analysis
                "primary_tool_name": primary_tool,
                "tool_category": tool_category,
                "has_mcp_tools": has_mcp_tools,
                "tool_input_summary": tool_input_summary[:200],
                "tool_output_summary": tool_output_summary[:200],
                "tool_success": tool_success,
                "tool_calls_count": len(detailed_tool_calls),
                "tool_results_count": len(detailed_tool_results),

                # Conversation metrics
                "conversation_length": conversation_length,
                "message_count": message_count,
                "user_turns": user_turns,
                "assistant_turns": assistant_turns,
                "has_conversation_errors": has_errors,

                # Token usage
                "total_tokens": safe_get_attr(run, 'total_tokens', 0) or 0,
                "prompt_tokens": safe_get_attr(run, 'prompt_tokens', 0) or 0,
                "completion_tokens": safe_get_attr(run, 'completion_tokens', 0) or 0,

                # Feedback metrics
                "feedback_count": len(feedback_data),
                "has_evaluator_scores": len(evaluator_scores) > 0,
                "feedback_score_avg": feedback_score_avg,
                "feedback_categories": '; '.join(set(feedback_categories)) if feedback_categories else '',

                # Trace context
                "runs_in_trace": runs_in_trace,
                "trace_start_time": trace_info.get('start_time', ''),
                "trace_end_time": trace_info.get('end_time', ''),

                # Import metadata
                "imported_at": datetime.now().isoformat(),

                # Debug data (if enabled)
                "debug_raw_messages": SafeJSONHandler.safe_dumps(self.message_extractor.extract_raw_messages(inputs), '[]') if self.debug else '',
            }

            # Add evaluator score columns (dynamic)
            row.update(evaluator_scores)

            # Validate and enhance the row
            row = DataValidator.validate_extraction(row)

            return row

        except Exception as e:
            if self.debug:
                logging.error(f"Error converting run {getattr(run, 'id', 'unknown')} to table row: {e}")
            return None

    def convert_run_to_table_row(self, run, run_index: int = 0, project_name: str = "") -> Optional[Dict[str, Any]]:
        """Convert a LangSmith run to a comprehensive table row format.

        Args:
            run: LangSmith run object
            run_index: Index of the run
            project_name: Name of the project

        Returns:
            Dictionary representing table row, or None if conversion failed
        """
        try:
            def safe_get_attr(obj, attr, default=None):
                try:
                    return getattr(obj, attr, default)
                except Exception:
                    return default

            run_id = str(safe_get_attr(run, 'id', f'unknown_{run_index}'))

            # Get comprehensive feedback data and evaluator scores
            if self.debug:
                logging.info(f"Processing run {run_id}: name='{safe_get_attr(run, 'name', 'unnamed')}', "
                           f"status='{safe_get_attr(run, 'status', 'unknown')}'")

            feedback_data = self.feedback_extractor.get_feedback_for_run(run_id)
            evaluator_scores, evaluator_metadata = self.feedback_extractor.extract_evaluator_scores(feedback_data)

            # Extract detailed tool calls and results
            detailed_tool_calls = self.tool_extractor.extract_tool_calls_detailed(run)
            detailed_tool_results = self.tool_extractor.extract_tool_results_detailed(run)

            # Perform conversation analysis
            conversation_analysis = self.conversation_extractor.extract_conversation_analysis(run)

            if len(feedback_data) > 0 or len(evaluator_scores) > 0:
                logging.info(f"🎯 Run {run_id} HAS DATA: feedback_count={len(feedback_data)}, "
                           f"evaluator_scores_count={len(evaluator_scores)}")
                if len(feedback_data) > 0:
                    logging.info(f"  📝 Sample feedback keys: {[f.get('key', 'no-key') for f in feedback_data[:3]]}")
                if len(evaluator_scores) > 0:
                    logging.info(f"  📊 Sample evaluator columns: {list(evaluator_scores.keys())[:5]}")
            elif self.debug:
                logging.info(f"ℹ️ Run {run_id}: No feedback/evaluator data found")

            inputs = safe_get_attr(run, 'inputs')

            # Extract raw messages (as seen in LangSmith UI)
            raw_messages = self.message_extractor.extract_raw_messages(inputs)

            # Extract conversation parts (backwards compatible)
            system_prompt, user_messages, assistant_messages, tool_calls = self.extract_conversation_parts(inputs)

            outputs = safe_get_attr(run, 'outputs')
            output_content = ""
            output_metadata = {}

            if outputs and isinstance(outputs, dict):
                if 'output' in outputs:
                    output_content = outputs['output']
                elif 'content' in outputs:
                    output_content = outputs['content']
                output_metadata = {k: v for k, v in outputs.items() if k not in ['output', 'content']}

            # Extract extended metadata (including thread_id)
            extended_metadata = self.metadata_extractor.extract_extended_metadata(run)

            row = {
                "run_id": run_id,
                "run_name": safe_get_attr(run, 'name', 'unnamed'),
                "project_name": project_name,
                "start_time": str(safe_get_attr(run, 'start_time', '')),
                "end_time": str(safe_get_attr(run, 'end_time', '')),
                "status": safe_get_attr(run, 'status', 'unknown'),
                "run_type": safe_get_attr(run, 'run_type', 'unknown'),

                # Raw messages (new - as seen in LangSmith UI)
                "raw_messages_json": SafeJSONHandler.safe_dumps(raw_messages, '[]'),
                "raw_messages_count": len(raw_messages),

                # Processed conversation parts (existing)
                "system_prompt": system_prompt[:32000] if system_prompt else '',
                "user_messages_json": SafeJSONHandler.safe_dumps(user_messages, '[]'),
                "assistant_messages_json": SafeJSONHandler.safe_dumps(assistant_messages, '[]'),
                "tool_calls_json": SafeJSONHandler.safe_dumps(tool_calls, '[]'),

                "output_content": str(output_content)[:32000] if output_content else '',
                "output_metadata_json": SafeJSONHandler.safe_dumps(output_metadata, '{}'),
                "input_metadata_json": SafeJSONHandler.safe_dumps(
                    {k: v for k, v in (inputs or {}).items() if k not in ['input', 'messages']}, '{}'
                ),
                "error_json": SafeJSONHandler.safe_dumps(safe_get_attr(run, 'error')),
                "execution_order": safe_get_attr(run, 'execution_order', 0) or 0,
                "child_execution_order": safe_get_attr(run, 'child_execution_order', 0) or 0,
                "parent_run_id": str(safe_get_attr(run, 'parent_run_id', '')) if safe_get_attr(run, 'parent_run_id') else None,
                "session_id": str(safe_get_attr(run, 'session_id', '')) if safe_get_attr(run, 'session_id') else None,
                "total_tokens": safe_get_attr(run, 'total_tokens', 0) or 0,
                "prompt_tokens": safe_get_attr(run, 'prompt_tokens', 0) or 0,
                "completion_tokens": safe_get_attr(run, 'completion_tokens', 0) or 0,
                "imported_at": datetime.now().isoformat(),

                # Comprehensive feedback and evaluation data
                "feedback_json": SafeJSONHandler.safe_dumps(feedback_data, '[]'),
                "feedback_count": len(feedback_data),
                "evaluator_metadata_json": SafeJSONHandler.safe_dumps(evaluator_metadata, '{}'),
                "has_evaluator_scores": len(evaluator_scores) > 0,

                # Detailed tool analysis
                "detailed_tool_calls_json": SafeJSONHandler.safe_dumps(detailed_tool_calls, '[]'),
                "detailed_tool_results_json": SafeJSONHandler.safe_dumps(detailed_tool_results, '[]'),
                "detailed_tool_calls_count": len(detailed_tool_calls),
                "detailed_tool_results_count": len(detailed_tool_results),

                # Comprehensive conversation analysis
                "conversation_analysis_json": SafeJSONHandler.safe_dumps(conversation_analysis, '{}'),
                "conversation_total_characters": conversation_analysis.get('total_characters', 0),
                "conversation_turns": conversation_analysis.get('conversation_turns', 0),
                "conversation_has_errors": conversation_analysis.get('has_errors', False),
                "conversation_unique_tools": SafeJSONHandler.safe_dumps(conversation_analysis.get('unique_tools_used', []), '[]')
            }

            # Add extended metadata (includes thread_id)
            row.update(extended_metadata)

            # Add evaluator scores as individual columns
            row.update(evaluator_scores)

            # Calculate duration
            start_time = safe_get_attr(run, 'start_time')
            end_time = safe_get_attr(run, 'end_time')

            if start_time and end_time:
                try:
                    row["duration_seconds"] = (end_time - start_time).total_seconds()
                except Exception:
                    row["duration_seconds"] = None
            else:
                row["duration_seconds"] = None

            # Validate and enhance the row
            row = DataValidator.validate_extraction(row)

            return row

        except Exception as e:
            logging.error(f"Error converting run to table row: {e}")
            if self.debug:
                import traceback
                logging.error(traceback.format_exc())
            return None