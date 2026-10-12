"""
LangSmith Trace Extractor for Keboola

A comprehensive tool for extracting traces from LangSmith projects and outputting them as tables for analysis.
Includes comprehensive feedback data, evaluator scores with corrections, conversation analysis,
detailed tool call/result extraction, thread_id, raw messages, comprehensive metadata, and rate limiting.
"""

from .core.extractor import LangSmithTraceExtractor

__version__ = "1.0.0"
__all__ = ["LangSmithTraceExtractor"]