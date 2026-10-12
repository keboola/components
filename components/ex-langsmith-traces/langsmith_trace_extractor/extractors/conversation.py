"""Conversation analysis functionality for LangSmith traces."""

import logging
from typing import Dict, List, Any


class ConversationExtractor:
    """Handles conversation analysis and extraction from LangSmith runs."""

    def __init__(self, debug: bool = False):
        """Initialize the conversation extractor.

        Args:
            debug: Enable debug logging
        """
        self.debug = debug

    def extract_conversation_analysis(self, run) -> Dict[str, Any]:
        """Analyze the conversation structure and content.

        Args:
            run: LangSmith run object

        Returns:
            Dictionary containing conversation analysis metrics
        """
        analysis = {
            "total_messages": 0,
            "user_messages": 0,
            "assistant_messages": 0,
            "system_messages": 0,
            "tool_messages": 0,
            "total_characters": 0,
            "tool_calls_count": 0,
            "tool_results_count": 0,
            "unique_tools_used": set(),
            "conversation_turns": 0,
            "has_errors": False,
            "error_messages": []
        }

        try:
            if hasattr(run, 'inputs') and run.inputs and 'input' in run.inputs:
                conversation = run.inputs['input']
                if isinstance(conversation, list):
                    analysis["total_messages"] = len(conversation)

                    for msg in conversation:
                        if isinstance(msg, dict):
                            role = msg.get('role')
                            if role == 'user':
                                analysis["user_messages"] += 1
                            elif role == 'assistant':
                                analysis["assistant_messages"] += 1
                            elif role == 'system':
                                analysis["system_messages"] += 1
                            elif role == 'tool':
                                analysis["tool_messages"] += 1

                            # Count characters in text content
                            content = msg.get('content', [])
                            if isinstance(content, list):
                                for item in content:
                                    if isinstance(item, dict):
                                        if item.get('type') == 'text':
                                            text = item.get('text', '')
                                            analysis["total_characters"] += len(text)
                                        elif item.get('type') == 'tool-call':
                                            analysis["tool_calls_count"] += 1
                                            tool_name = item.get('toolName')
                                            if tool_name:
                                                analysis["unique_tools_used"].add(tool_name)
                                        elif item.get('type') == 'tool-result':
                                            analysis["tool_results_count"] += 1
                                            # Check for errors
                                            output = item.get('output', {})
                                            if isinstance(output, dict):
                                                value = output.get('value', {})
                                                if isinstance(value, dict) and value.get('isError'):
                                                    analysis["has_errors"] = True
                                                    analysis["error_messages"].append(str(value))

            # Calculate conversation turns (user-assistant pairs)
            analysis["conversation_turns"] = min(analysis["user_messages"], analysis["assistant_messages"])

            # Convert set to list for JSON serialization
            analysis["unique_tools_used"] = list(analysis["unique_tools_used"])

        except Exception as e:
            if self.debug:
                logging.warning(f"Error analyzing conversation for run {getattr(run, 'id', 'unknown')}: {e}")

        return analysis