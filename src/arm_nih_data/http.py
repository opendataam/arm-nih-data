import logging
import time

import requests

from . import config

log = logging.getLogger(__name__)


class Client:
    def __init__(self, delay: float = config.HTTP_DELAY):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = config.USER_AGENT
        self.delay = delay
        self._last = 0.0

    def wait(self) -> None:
        remaining = self.delay - (time.monotonic() - self._last)
        if remaining > 0:
            time.sleep(remaining)

    def mark(self) -> None:
        """Record a request that was sent through the session directly."""
        self._last = time.monotonic()

    def get(self, url: str, **kwargs) -> requests.Response:
        last_error = None
        for attempt in range(1, config.HTTP_RETRIES + 1):
            self.wait()
            try:
                response = self.session.get(url, timeout=config.HTTP_TIMEOUT, **kwargs)
                self._last = time.monotonic()
                if response.status_code >= 500:
                    raise requests.HTTPError(f"HTTP {response.status_code}", response=response)
                response.raise_for_status()
                return response
            except requests.RequestException as error:
                last_error = error
                self._last = time.monotonic()
                if attempt < config.HTTP_RETRIES:
                    time.sleep(3 * attempt)
        raise RuntimeError(f"GET {url} failed after {config.HTTP_RETRIES} attempts") from last_error
