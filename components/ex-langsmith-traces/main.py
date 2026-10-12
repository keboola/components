#!/usr/bin/env python3
"""
Main entry point for the LangSmith Trace Extractor Keboola component.

This module provides the main function that initializes the extractor and runs the extraction process.
"""

import logging
from keboola.component import CommonInterface
from langsmith_trace_extractor import LangSmithTraceExtractor


def main():
    """Main function for the Keboola component."""
    REQUIRED_PARAMETERS = ["#langchain_api_key"]

    try:
        ci = CommonInterface()
        ci.validate_configuration_parameters(REQUIRED_PARAMETERS)

        extractor = LangSmithTraceExtractor(ci)
        rows_extracted = extractor.extract_and_save_traces()

        logging.info(f"Successfully extracted {rows_extracted} trace records with comprehensive feedback, "
                    f"evaluator scores, conversation analysis, detailed tool data, thread_id, raw messages, "
                    f"and rate limiting")

    except ValueError as ve:
        logging.error(f"Configuration error: {ve}")
        exit(1)
    except Exception as e:
        logging.error(f"Application error: {e}")
        exit(2)


if __name__ == "__main__":
    main()