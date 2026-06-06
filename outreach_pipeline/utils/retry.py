"""
Retry decorator with exponential backoff.
Handles transient API failures gracefully.
"""

import time
import functools
import random
from typing import Callable, Type, Tuple

from utils.logger import get_logger
from config.settings import settings

logger = get_logger("retry")


def retry(
    max_attempts: int = None,
    backoff_base: float = None,
    backoff_max: float = None,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    on_failure=None,
):
    """
    Decorator factory for retrying functions with exponential backoff + jitter.

    Args:
        max_attempts: Max number of total attempts (default from settings)
        backoff_base: Multiplier for exponential backoff (default from settings)
        backoff_max: Cap on backoff delay in seconds (default from settings)
        exceptions: Tuple of exception types to catch and retry
        on_failure: Optional callable(attempt, exc) called on each failure
    """
    _max_attempts = max_attempts or settings.MAX_RETRIES
    _backoff_base = backoff_base or settings.RETRY_BACKOFF_BASE
    _backoff_max = backoff_max or settings.RETRY_BACKOFF_MAX

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(1, _max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    if attempt == _max_attempts:
                        logger.error(
                            f"[{func.__name__}] All {_max_attempts} attempts failed. "
                            f"Last error: {exc}"
                        )
                        if on_failure:
                            on_failure(attempt, exc)
                        raise

                    # Exponential backoff with full jitter
                    delay = min(_backoff_base ** attempt, _backoff_max)
                    jitter = random.uniform(0, delay * 0.3)
                    total = delay + jitter

                    logger.warning(
                        f"[{func.__name__}] Attempt {attempt}/{_max_attempts} failed: {exc}. "
                        f"Retrying in {total:.1f}s..."
                    )
                    time.sleep(total)

            raise last_exc  # unreachable but satisfies type checkers

        return wrapper

    return decorator


class RateLimitError(Exception):
    """Raised when an API returns HTTP 429 Too Many Requests."""
    pass


class APIError(Exception):
    """General API error with status code."""
    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = status_code
