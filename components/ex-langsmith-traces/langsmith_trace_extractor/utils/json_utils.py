"""JSON handling utilities for safe serialization."""

import json
from typing import Any


class SafeJSONHandler:
    """Handles JSON serialization with safety checks and size limits."""

    @staticmethod
    def safe_dumps(obj: Any, default: str = '{}', max_length: int = 15000000) -> str:
        """Safely serialize JSON with size limits.

        Args:
            obj: The object to serialize
            default: Default value to return if serialization fails
            max_length: Maximum length of the serialized string

        Returns:
            JSON string, truncated if necessary
        """
        try:
            if obj is None:
                return default

            result = json.dumps(obj, default=str)

            if len(result) > max_length:
                truncated = result[:max_length]
                last_quote = truncated.rfind('"')
                if last_quote > max_length - 1000:
                    truncated = truncated[:last_quote + 1]
                return truncated + '... [TRUNCATED]'

            return result
        except Exception:
            return default