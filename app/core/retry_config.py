"""Centralized retry configuration for HTTP and API operations."""

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import httpx

# Standard retry decorator for HTTP operations
STANDARD_RETRY = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
    reraise=True,
)

# More aggressive retry for critical operations
AGGRESSIVE_RETRY = retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
    reraise=True,
)

# Lightweight retry for quick operations
QUICK_RETRY = retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=1, max=5),
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
    reraise=True,
)
