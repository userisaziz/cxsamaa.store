import logging
import time
from functools import wraps
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

def retry_with_backoff(max_attempts=3, initial_wait=1, max_wait=60):
    """
    Decorator for retrying functions with exponential backoff.
    Use this for R2/S3 operations specifically.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            attempt = 0
            while attempt < max_attempts:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    attempt += 1
                    if attempt >= max_attempts:
                        logger.error(f"Function {func.__name__} failed after {max_attempts} attempts: {e}")
                        raise
                    
                    wait_time = min(initial_wait * (2 ** (attempt - 1)), max_wait)
                    logger.warning(f"Function {func.__name__} failed (attempt {attempt}/{max_attempts}). Retrying in {wait_time}s... Error: {e}")
                    time.sleep(wait_time)
        return wrapper
    return decorator

def _is_retryable(exc: BaseException) -> bool:
    """Transient failures only.

    ``PipelineHalted`` is a deliberate stop (bad input, empty transcript) and
    programming/validation errors cannot succeed on a second try; retrying them
    only multiplied the stage's runtime (e.g. an empty transcript ran STT three
    times with backoff before halting) and pushed long stages past the
    Cloud Tasks dispatch deadline.
    """
    from src.workers.pipeline_control import PipelineHalted

    if isinstance(exc, (PipelineHalted, ValueError, TypeError, KeyError, AttributeError,
                        NotImplementedError, AssertionError)):
        return False
    return isinstance(exc, Exception)


# Pipeline stage retry decorator - used across all worker modules
pipeline_retry = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=60),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)