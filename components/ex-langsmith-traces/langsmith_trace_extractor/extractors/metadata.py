"""Metadata extraction functionality for LangSmith traces."""

import logging
from typing import Dict, Any
from ..utils.json_utils import SafeJSONHandler


class MetadataExtractor:
    """Handles extraction of extended metadata from LangSmith runs."""

    def __init__(self, debug: bool = False):
        """Initialize the metadata extractor.

        Args:
            debug: Enable debug logging
        """
        self.debug = debug

    def extract_extended_metadata(self, run) -> Dict[str, Any]:
        """Extract extended metadata from run object including thread_id.

        Args:
            run: LangSmith run object

        Returns:
            Dictionary containing extended metadata
        """
        metadata = {}

        try:
            # Extract tags
            tags = getattr(run, 'tags', [])
            metadata['tags_json'] = SafeJSONHandler.safe_dumps(tags, '[]')
            metadata['tags_count'] = len(tags) if tags else 0

            # Extract extra metadata
            extra = getattr(run, 'extra', {})
            metadata['extra_metadata_json'] = SafeJSONHandler.safe_dumps(extra, '{}')

            # Extract serialized information
            serialized = getattr(run, 'serialized', {})
            metadata['serialized_json'] = SafeJSONHandler.safe_dumps(serialized, '{}')

            # Extract events
            events = getattr(run, 'events', [])
            metadata['events_json'] = SafeJSONHandler.safe_dumps(events, '[]')
            metadata['events_count'] = len(events) if events else 0

            # Extract trace_id if available
            trace_id = getattr(run, 'trace_id', None)
            metadata['trace_id'] = str(trace_id) if trace_id else None

            # Extract thread_id - check multiple possible locations
            thread_id = None

            # Check direct attribute
            if hasattr(run, 'thread_id'):
                thread_id = getattr(run, 'thread_id', None)

            # Check in extra metadata
            if not thread_id and extra:
                thread_id = extra.get('thread_id') or extra.get('threadId')

            # Check in tags (sometimes stored there)
            if not thread_id and tags:
                for tag in tags:
                    if isinstance(tag, str) and 'thread' in tag.lower():
                        if ':' in tag:
                            parts = tag.split(':')
                            if len(parts) == 2 and 'thread' in parts[0].lower():
                                thread_id = parts[1]
                                break

            # Check inputs for thread_id
            inputs = getattr(run, 'inputs', {})
            if not thread_id and inputs:
                thread_id = inputs.get('thread_id') or inputs.get('threadId')

                # Sometimes thread_id is nested in metadata
                if 'metadata' in inputs:
                    metadata_dict = inputs['metadata']
                    if isinstance(metadata_dict, dict):
                        thread_id = metadata_dict.get('thread_id') or metadata_dict.get('threadId')

            # Check session_id as fallback (sometimes used as thread identifier)
            if not thread_id:
                session_id = getattr(run, 'session_id', None)
                if session_id:
                    # Only use session_id as thread_id if it looks like a thread identifier
                    session_str = str(session_id)
                    if 'thread' in session_str.lower() or len(session_str) > 10:
                        thread_id = session_str

            metadata['thread_id'] = str(thread_id) if thread_id else None

            # Extract dotted_order if available
            dotted_order = getattr(run, 'dotted_order', None)
            metadata['dotted_order'] = str(dotted_order) if dotted_order else None

            # Extract reference_example_id if available
            reference_example_id = getattr(run, 'reference_example_id', None)
            metadata['reference_example_id'] = str(reference_example_id) if reference_example_id else None

            # Log debug info about thread_id extraction if debug is enabled
            if self.debug:
                run_id = getattr(run, 'id', 'unknown')
                logging.info(f"Run {run_id}: thread_id='{metadata['thread_id']}', "
                           f"trace_id='{metadata['trace_id']}', "
                           f"session_id='{getattr(run, 'session_id', None)}'")

        except Exception as e:
            if self.debug:
                logging.warning(f"Error extracting extended metadata: {e}")

        return metadata