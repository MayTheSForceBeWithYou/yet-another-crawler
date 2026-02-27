import asyncio
import logging
from typing import Callable, TypeVar, Any

log = logging.getLogger("doc_crawler.retry")

T = TypeVar("T")


async def retry_async(
    fn: Callable[..., Any],
    *args: Any,
    max_attempts: int = 3,
    backoff_base_ms: int = 1000,
    backoff_max_ms: int = 30000,
    exceptions: tuple = (Exception,),
    **kwargs: Any,
) -> Any:
    """
    Retry an async callable with exponential backoff.

    Args:
        fn: Async callable to retry.
        *args: Positional args forwarded to fn.
        max_attempts: Total number of attempts (not retries).
        backoff_base_ms: Base delay in milliseconds (doubles each attempt).
        backoff_max_ms: Cap on delay in milliseconds.
        exceptions: Exception types that trigger a retry.
        **kwargs: Keyword args forwarded to fn.
    """
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return await fn(*args, **kwargs)
        except exceptions as exc:
            last_exc = exc
            if attempt == max_attempts:
                break
            delay_ms = min(backoff_base_ms * (2 ** (attempt - 1)), backoff_max_ms)
            log.warning(
                "Attempt %d/%d failed (%s). Retrying in %.1fs…",
                attempt,
                max_attempts,
                exc,
                delay_ms / 1000,
            )
            await asyncio.sleep(delay_ms / 1000)
    raise last_exc  # type: ignore[misc]
