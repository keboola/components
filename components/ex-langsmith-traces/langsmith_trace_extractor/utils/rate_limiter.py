"""Rate limiting utilities for API requests."""

import logging
import time
import random
from typing import Any, Callable


class RateLimiter:
    """Handles rate limiting with exponential backoff for API requests."""

    def __init__(self, base_delay: float = 5.0, max_retries: int = 8,
                 backoff_multiplier: float = 2.5, max_delay: float = 120.0,
                 debug: bool = False):
        """Initialize the rate limiter.

        Args:
            base_delay: Base delay between requests in seconds
            max_retries: Maximum number of retry attempts
            backoff_multiplier: Multiplier for exponential backoff
            max_delay: Maximum delay between retries in seconds
            debug: Enable debug logging
        """
        self.base_delay = base_delay
        self.max_retries = max_retries
        self.backoff_multiplier = backoff_multiplier
        self.max_delay = max_delay
        self.debug = debug

        logging.info(f"Rate limiting configured: base_delay={self.base_delay}s, "
                    f"max_retries={self.max_retries}, backoff_multiplier={self.backoff_multiplier}, "
                    f"max_delay={self.max_delay}s")

    def execute_request(self, request_func: Callable, *args, **kwargs) -> Any:
        """Execute a request with exponential backoff rate limiting.

        Args:
            request_func: The function to execute
            *args: Arguments to pass to the function
            **kwargs: Keyword arguments to pass to the function

        Returns:
            The result of the function call

        Raises:
            Exception: If all retry attempts are exhausted
        """
        last_exception = None

        for attempt in range(self.max_retries + 1):
            try:
                # Add base delay before each request (except first attempt)
                if attempt > 0:
                    delay = min(self.base_delay * (self.backoff_multiplier ** (attempt - 1)), self.max_delay)
                    # Add jitter to prevent thundering herd
                    jitter = random.uniform(0.1, 0.5) * delay
                    total_delay = delay + jitter

                    if self.debug:
                        logging.info(f"Rate limit delay: {total_delay:.2f}s (attempt {attempt + 1}/{self.max_retries + 1})")
                    time.sleep(total_delay)

                # Always add base delay between requests (even on first attempt)
                if self.base_delay > 0:
                    time.sleep(self.base_delay)

                # Execute the request
                return request_func(*args, **kwargs)

            except Exception as e:
                last_exception = e
                error_str = str(e).lower()

                # Check if it's a rate limit error
                is_rate_limit = any(indicator in error_str for indicator in [
                    '429', 'rate limit', 'too many requests', 'quota exceeded'
                ])

                if is_rate_limit:
                    if attempt < self.max_retries:
                        delay = min(self.base_delay * (self.backoff_multiplier ** attempt), self.max_delay)
                        jitter = random.uniform(0.1, 0.5) * delay
                        total_delay = delay + jitter

                        logging.warning(f"Rate limit hit (attempt {attempt + 1}): {e}. Retrying in {total_delay:.2f}s")
                        time.sleep(total_delay)
                        continue
                    else:
                        logging.error(f"Rate limit exceeded after {self.max_retries} retries: {e}")
                        raise e
                else:
                    # Non-rate-limit error, re-raise immediately
                    raise e

        # If we get here, we've exhausted all retries
        if last_exception:
            raise last_exception