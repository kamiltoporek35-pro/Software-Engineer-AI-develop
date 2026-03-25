import httpx
import asyncio
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.exceptions import NetworkError
from app.core.retry_config import STANDARD_RETRY
from app.utils.browser_utils import get_browser_headers, get_json_headers
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Callable, Optional

logger = get_logger(__name__)

_client: httpx.AsyncClient | None = None
_semaphore: asyncio.Semaphore | None = None


async def init_http_client() -> None:
    global _client, _semaphore
    settings = get_settings()

    _semaphore = asyncio.Semaphore(settings.rate_limit_burst)

    _client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.http_timeout_seconds),
        follow_redirects=True,
        max_redirects=10,
        http2=True,
        limits=httpx.Limits(
            max_keepalive_connections=20,
            max_connections=100,
            keepalive_expiry=30,
        ),
    )
    logger.info("http_client_initialized", timeout=settings.http_timeout_seconds, rate_limit_burst=settings.rate_limit_burst)


async def close_http_client() -> None:
    global _client
    if _client:
        await _client.aclose()
        _client = None
    logger.info("http_client_closed")


class HTTPService:
    def __init__(self):
        self._settings = get_settings()

    @STANDARD_RETRY
    async def _fetch_impl(
        self,
        url: str,
        headers_fn: Callable[[], dict[str, str]],
        log_event: str,
    ) -> tuple[str, int, dict[str, str]]:
        """
        Internal implementation for HTTP fetch with retry logic.
        Handles rate limiting, retries, and error handling.
        
        Args:
            url: URL to fetch
            headers_fn: Function that returns headers dict
            log_event: Event name for logging
            
        Returns:
            Tuple of (response_text, status_code, response_headers)
        """
        if not _client or not _semaphore:
            raise NetworkError("HTTP client not initialized")

        async with _semaphore:
            await asyncio.sleep(1 / self._settings.rate_limit_requests_per_second)

            try:
                headers = headers_fn()
                response = await _client.get(url, headers=headers)

                logger.info(
                    log_event,
                    url=url,
                    status_code=response.status_code,
                    content_length=len(response.content),
                )

                # Handle rate limiting specifically
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", 60))
                    logger.warning("http_fetch_rate_limited", url=url, retry_after=retry_after)
                    await asyncio.sleep(retry_after)
                    raise httpx.NetworkError("Rate limited")

                response.raise_for_status()
                return response.text, response.status_code, dict(response.headers)

            except httpx.HTTPStatusError as e:
                logger.warning("http_fetch_status_error", url=url, status_code=e.response.status_code)
                raise NetworkError(
                    f"HTTP error {e.response.status_code}",
                    {"url": url, "status_code": e.response.status_code},
                )
            except httpx.TimeoutException:
                logger.warning("http_fetch_timeout", url=url)
                raise NetworkError("Request timeout", {"url": url})
            except httpx.NetworkError as e:
                logger.warning("http_fetch_network_error", url=url, error=str(e))
                raise NetworkError(str(e), {"url": url})

    async def fetch(self, url: str) -> tuple[str, int, dict[str, str]]:
        """
        Fetch URL with standard browser headers.
        
        Args:
            url: URL to fetch
            
        Returns:
            Tuple of (response_text, status_code, response_headers)
        """
        return await self._fetch_impl(url, get_browser_headers, "http_fetch")

    async def fetch_json(self, url: str) -> tuple[str, int, dict[str, str]]:
        """
        Fetch URL with JSON API headers.
        
        Args:
            url: URL to fetch (typically an API endpoint)
            
        Returns:
            Tuple of (response_text, status_code, response_headers)
        """
        return await self._fetch_impl(url, get_json_headers, "http_fetch_json")

    async def fetch_with_redirect_chain(self, url: str) -> tuple[str, str, int]:
        """
        Fetch URL and return final URL after redirects.
        
        Args:
            url: URL to fetch
            
        Returns:
            Tuple of (response_text, final_url, status_code)
        """
        if not _client or not _semaphore:
            raise NetworkError("HTTP client not initialized")

        async with _semaphore:
            await asyncio.sleep(1 / self._settings.rate_limit_requests_per_second)

            headers = get_browser_headers()
            response = await _client.get(url, headers=headers)
            response.raise_for_status()
            final_url = str(response.url)
            return response.text, final_url, response.status_code
