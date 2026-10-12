"""Message extraction functionality for LangSmith traces."""

import logging
from typing import Dict, List, Any


class MessageExtractor:
    """Handles extraction of raw messages from LangSmith runs."""

    def __init__(self, debug: bool = False):
        """Initialize the message extractor.

        Args:
            debug: Enable debug logging
        """
        self.debug = debug

    def extract_raw_messages(self, inputs) -> List[Dict[str, Any]]:
        """Extract raw messages array from inputs (as seen in LangSmith UI).

        Args:
            inputs: Input data from a LangSmith run

        Returns:
            List of message dictionaries
        """
        try:
            if inputs and isinstance(inputs, dict):
                # Check for messages in inputs
                if 'messages' in inputs:
                    messages = inputs['messages']
                    if isinstance(messages, list):
                        return messages

                # Sometimes messages are nested differently
                if 'input' in inputs and isinstance(inputs['input'], dict):
                    if 'messages' in inputs['input']:
                        messages = inputs['input']['messages']
                        if isinstance(messages, list):
                            return messages

                # Check if input itself is the messages array
                if 'input' in inputs and isinstance(inputs['input'], list):
                    # Check if this looks like a messages array (has role/content structure)
                    input_list = inputs['input']
                    if input_list and isinstance(input_list[0], dict) and 'role' in input_list[0]:
                        return input_list

            return []
        except Exception as e:
            if self.debug:
                logging.warning(f"Error extracting raw messages: {e}")
            return []