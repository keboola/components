"""Feedback extraction functionality for LangSmith traces."""

import logging
import time
from typing import Dict, List, Any
from langsmith import Client


class FeedbackExtractor:
    """Handles extraction of feedback and evaluator scores from LangSmith runs."""

    def __init__(self, client: Client, debug: bool = False):
        """Initialize the feedback extractor.

        Args:
            client: LangSmith client instance
            debug: Enable debug logging
        """
        self.client = client
        self.debug = debug

    def get_feedback_for_run(self, run_id: str) -> List[Dict[str, Any]]:
        """Get comprehensive feedback data for a specific run with retries.

        Args:
            run_id: The run ID to get feedback for

        Returns:
            List of feedback items with comprehensive data
        """
        logging.info(f"🔍 ATTEMPTING FEEDBACK EXTRACTION for run {run_id}")

        # Force synchronous request with multiple retries
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                logging.info(f"  📡 Attempt {attempt + 1}/{max_attempts}: Making feedback API call...")

                # Add extra delay before feedback requests
                time.sleep(1.0)  # Reduced feedback delay since these seem to work

                feedback_list = list(self.client.list_feedback(run_ids=[run_id]))

                logging.info(f"  ✅ SUCCESS: API returned {len(feedback_list)} feedback items for run {run_id}")

                if len(feedback_list) == 0:
                    logging.warning(f"  ⚠️  No feedback items found for run {run_id}")
                    return []

                feedback_data = []
                for i, feedback in enumerate(feedback_list):
                    logging.info(f"    Processing feedback item {i+1}: key='{getattr(feedback, 'key', 'NO_KEY')}', "
                               f"score={getattr(feedback, 'score', 'NO_SCORE')}")

                    feedback_item = {
                        'feedback_id': str(feedback.id) if hasattr(feedback, 'id') else '',
                        'run_id': str(getattr(feedback, 'run_id', run_id)),
                        'key': getattr(feedback, 'key', ''),
                        'score': getattr(feedback, 'score', None),
                        'value': getattr(feedback, 'value', None),
                        'comment': getattr(feedback, 'comment', ''),
                        'correction': getattr(feedback, 'correction', None),
                        'feedback_source_type': getattr(feedback, 'feedback_source_type', None),
                        'feedback_source_id': str(getattr(feedback, 'feedback_source_id', None)) if getattr(feedback, 'feedback_source_id', None) else None,
                        'created_at': str(getattr(feedback, 'created_at', '')) if getattr(feedback, 'created_at') else '',
                        'modified_at': str(getattr(feedback, 'modified_at', '')) if getattr(feedback, 'modified_at') else ''
                    }
                    feedback_data.append(feedback_item)

                logging.info(f"  🎯 FEEDBACK EXTRACTION SUCCESS: {len(feedback_data)} items processed for run {run_id}")
                return feedback_data

            except Exception as e:
                error_str = str(e).lower()
                is_rate_limit = any(indicator in error_str for indicator in ['429', 'rate limit', 'too many requests'])

                if is_rate_limit:
                    logging.error(f"  🚨 RATE LIMIT (attempt {attempt + 1}): {e}")
                    if attempt < max_attempts - 1:
                        wait_time = (attempt + 1) * 5  # Exponential backoff
                        logging.info(f"  ⏳ Waiting {wait_time} seconds before retry...")
                        time.sleep(wait_time)
                        continue
                else:
                    logging.error(f"  ❌ NON-RATE-LIMIT ERROR (attempt {attempt + 1}): {e}")
                    break

        logging.error(f"🔴 FEEDBACK EXTRACTION FAILED for run {run_id} after {max_attempts} attempts")
        return []

    def extract_evaluator_scores(self, feedback_data: List[Dict[str, Any]]) -> tuple[Dict[str, Any], Dict[str, Any]]:
        """Extract evaluator scores from feedback data into separate columns.

        Args:
            feedback_data: List of feedback items

        Returns:
            Tuple of (scores dict, evaluator metadata dict)
        """
        scores = {}
        evaluator_metadata = {}

        logging.info(f"🔄 PROCESSING {len(feedback_data)} feedback items for evaluator scores")

        for feedback in feedback_data:
            key = feedback.get('key', '')
            score = feedback.get('score')
            value = feedback.get('value')
            source_type = feedback.get('feedback_source_type')
            correction = feedback.get('correction')

            logging.info(f"    🏷️  Processing feedback key='{key}', score={score}, value_type={type(value)}")

            # Create column-friendly names for evaluator scores
            if key:
                safe_key = key.replace(' ', '_').replace('-', '_').lower()

                # Store numeric scores
                if score is not None:
                    scores[f'eval_score_{safe_key}'] = score
                    logging.info(f"      ➕ Added score column: eval_score_{safe_key} = {score}")

                # Store string/categorical values
                if value is not None and value != score:
                    scores[f'eval_value_{safe_key}'] = str(value)
                    logging.info(f"      ➕ Added value column: eval_value_{safe_key} = {str(value)[:50]}...")

                # Store correction values if present
                if correction is not None:
                    scores[f'eval_correction_{safe_key}'] = str(correction)
                    logging.info(f"      ➕ Added correction column: eval_correction_{safe_key} = {str(correction)}")

                # Track comprehensive evaluator metadata
                evaluator_metadata[safe_key] = {
                    'source_type': source_type,
                    'has_score': score is not None,
                    'has_value': value is not None,
                    'has_correction': correction is not None,
                    'comment': feedback.get('comment', ''),
                    'feedback_id': feedback.get('feedback_id', ''),
                    'created_at': feedback.get('created_at', ''),
                    'modified_at': feedback.get('modified_at', '')
                }

        logging.info(f"🎯 FINAL EVALUATOR SCORES: {len(scores)} columns created, has_evaluator_scores={len(scores) > 0}")
        if len(scores) > 0:
            logging.info(f"   📊 Created columns: {list(scores.keys())[:10]}...")  # Show first 10 columns

        return scores, evaluator_metadata