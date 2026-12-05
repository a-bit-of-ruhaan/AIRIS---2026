"""Politeness enforcement: robots.txt policy checks, per-host rate limiting, and request_log."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx


@dataclass(frozen=True, slots=True)
class RobotsCheckResult:
    """Result of evaluating robots.txt policy separately from HTTP transport success."""

    allowed: bool
    directives: str
    crawl_delay: float


class RobotsPolicyChecker:
    """Cache and evaluate robots.txt rules per host."""

    def __init__(self, user_agent: str = "AIRIS-MoSPI-IndexBot/1.0", default_delay: float = 2.0) -> None:
        self.user_agent = user_agent
        self.default_delay = default_delay
        self._cache: dict[str, tuple[RobotFileParser, str, float]] = {}

    def check_url(self, url: str, client: httpx.Client | None = None) -> RobotsCheckResult:
        """Check whether robots.txt allows fetching the URL."""
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._cache:
            rp = RobotFileParser()
            directives = f"User-agent: * | Crawl-delay: {self.default_delay:.1f}"
            crawl_delay = self.default_delay
            if client is not None and parsed.scheme in ("http", "https"):
                robots_url = f"{base}/robots.txt"
                try:
                    resp = client.get(robots_url, timeout=5.0)
                    if resp.status_code == 200:
                        lines = resp.text.splitlines()
                        rp.parse(lines)
                        delay = rp.crawl_delay(self.user_agent) or rp.crawl_delay("*")
                        if delay is not None:
                            crawl_delay = max(float(delay), self.default_delay)
                        directives = f"robots.txt HTTP 200 | Crawl-delay: {crawl_delay:.1f}"
                    elif resp.status_code in (401, 403):
                        rp.disallow_all = True
                        directives = f"robots.txt HTTP {resp.status_code} | Disallow: /"
                    else:
                        rp.allow_all = True
                        directives = f"robots.txt HTTP {resp.status_code} | Default Allow"
                except httpx.HTTPError:
                    rp.allow_all = True
                    directives = "robots.txt unreachable | Polite default delay"
            else:
                rp.allow_all = True
            self._cache[base] = (rp, directives, crawl_delay)

        rp, directives, crawl_delay = self._cache[base]
        allowed = bool(rp.can_fetch(self.user_agent, url))
        return RobotsCheckResult(allowed=allowed, directives=directives, crawl_delay=crawl_delay)


class HostRateLimiter:
    """Enforce minimum per-host inter-request delay."""

    def __init__(self) -> None:
        self._last_request_ts: dict[str, float] = {}

    def wait_if_needed(self, host: str, delay_sec: float, sleep_enabled: bool = True) -> float:
        """Sleep remaining interval for host and return effective request rate (req/sec)."""
        now = time.monotonic()
        prev = self._last_request_ts.get(host)
        if prev is not None:
            elapsed = now - prev
            if elapsed < delay_sec and sleep_enabled:
                time.sleep(delay_sec - elapsed)
        self._last_request_ts[host] = time.monotonic()
        return round(1.0 / max(delay_sec, 0.1), 4)


def log_request(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    host: str,
    url_path: str,
    robots_allowed: bool,
    request_succeeded: bool,
    http_status: int | None,
    delay_sec: float,
    robots_directives: str | None,
    host_req_rate: float | None,
    logged_at: str,
) -> int:
    """Insert an audit row into request_log with robots_allowed separated from request_succeeded."""
    cur = conn.execute(
        """
        INSERT INTO request_log (
            run_id, host, url_path, robots_allowed, request_succeeded,
            http_status, delay_sec, robots_directives, host_req_rate, logged_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            host,
            url_path,
            1 if robots_allowed else 0,
            1 if request_succeeded else 0,
            http_status,
            float(delay_sec),
            robots_directives,
            host_req_rate,
            logged_at,
        ),
    )
    return int(cur.lastrowid)
