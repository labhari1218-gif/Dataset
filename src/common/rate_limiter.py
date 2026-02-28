"""
Simple polite request rate limiter (Milestone 2).

Used by evidence_collector.py when checking external evidence URLs.
Enforces a minimum delay between requests to the same domain.
"""

import time
from collections import defaultdict


class RateLimiter:
    """
    Enforces a minimum delay between consecutive requests to the same domain.

    Usage:
        limiter = RateLimiter(delay_seconds=2.0)
        limiter.wait("facebook.com")
        response = requests.get(url)
        limiter.wait("twitter.com")
        response2 = requests.get(url2)
    """

    def __init__(self, delay_seconds: float = 2.0) -> None:
        self.delay_seconds = delay_seconds
        self._last_request: dict[str, float] = defaultdict(float)

    def wait(self, domain: str) -> None:
        """Sleep if needed to respect the rate limit for this domain."""
        elapsed = time.monotonic() - self._last_request[domain]
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)
        self._last_request[domain] = time.monotonic()

    @staticmethod
    def domain_from_url(url: str) -> str:
        """Extract the netloc (domain) from a URL."""
        try:
            from urllib.parse import urlparse
            return urlparse(url).netloc
        except Exception:
            return url
