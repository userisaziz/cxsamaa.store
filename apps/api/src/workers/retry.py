import logging
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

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