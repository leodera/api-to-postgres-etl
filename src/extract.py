import logging
import random
import time
from typing import Callable, Iterator
import requests

logger = logging.getLogger(__name__)


class PermanentAPIError(Exception):
    """Raised on non-retryable client errors (e.g., 400, 401, 403, 404)."""


class TransientAPIError(Exception):
    """Raised on retryable rate-limit (429), server (5xx), or network errors."""


def _fetch_page_with_retries(
    session: requests.Session,
    url: str,
    params: dict,
    timeout: tuple[int, int],
    max_retries: int,
    base_delay: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[dict]:
    """Fetches a single API page with exponential backoff + jitter on transient failures."""
    for attempt in range(1, max_retries + 2):
        try:
            response = session.get(url, params=params, timeout=timeout)

            if response.status_code == 200:
                payload = response.json()
                if not isinstance(payload, list):
                    raise PermanentAPIError(f"Expected JSON list from API, got {type(payload).__name__}")
                return payload

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else base_delay * (2 ** (attempt - 1))
                raise TransientAPIError(f"Rate limited (429); suggested wait={wait}s")

            if response.status_code in {500, 502, 503, 504}:
                raise TransientAPIError(f"Server error ({response.status_code})")

            # Other 4xx errors are permanent bugs—fail fast
            raise PermanentAPIError(f"Permanent HTTP {response.status_code}: {response.text[:200]}")

        except (TransientAPIError, requests.Timeout, requests.ConnectionError) as exc:
            if attempt > max_retries:
                logger.error("Exhausted %d retries for params=%s: %s", max_retries, params, exc)
                raise RuntimeError(f"API request failed after {max_retries} retries: {exc}") from exc

            jitter = random.uniform(0, 0.5)
            backoff = base_delay * (2 ** (attempt - 1)) + jitter
            logger.warning(
                "Attempt %d/%d failed (%s). Retrying in %.2fs...",
                attempt,
                max_retries,
                exc,
                backoff,
            )
            sleep_fn(backoff)

    return []


def fetch_market_pages(
    base_url: str,
    pages: int = 2,
    per_page: int = 50,
    vs_currency: str = "usd",
    timeout: tuple[int, int] = (5, 20),
    max_retries: int = 3,
    base_delay: float = 1.0,
    session: requests.Session | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Iterator[dict]:
    """Lazily yields raw coin market dictionaries across paginated API responses."""
    owns_session = session is None
    active_session = session or requests.Session()
    active_session.headers.update({"Accept": "application/json", "User-Agent": "api-to-postgres-etl/1.0"})

    try:
        for page in range(1, pages + 1):
            params = {
                "vs_currency": vs_currency,
                "order": "market_cap_desc",
                "per_page": per_page,
                "page": page,
                "sparkline": "false",
            }
            logger.info("Fetching API page %d/%d (per_page=%d)...", page, pages, per_page)
            records = _fetch_page_with_retries(
                session=active_session,
                url=base_url,
                params=params,
                timeout=timeout,
                max_retries=max_retries,
                base_delay=base_delay,
                sleep_fn=sleep_fn,
            )
            if not records:
                logger.info("Received empty page %d; stopping pagination early.", page)
                break

            for record in records:
                yield record
    finally:
        if owns_session:
            active_session.close()
