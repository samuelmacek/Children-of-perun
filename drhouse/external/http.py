"""Safe, small HTTP client for external providers (stdlib only).

Trusted hosts only (no SSRF), timeouts, max 1 retry on transient server errors
(5xx/429; a timeout or unreachable host fails fast and is not retried),
HTTP 429 + Retry-After respected (no retry if it asks for > 10 s), response
size cap, TTL cache keyed by URL, short cooldown after a network failure.
"""
from __future__ import annotations

import os
import ssl
import time
import urllib.error
import urllib.request
from functools import lru_cache
from urllib.parse import urlsplit

TRUSTED_HOSTS = {"api.open-meteo.com", "archive-api.open-meteo.com", "opendata.shmu.sk"}
TIMEOUT = float(os.environ.get("DRHOUSE_EXT_TIMEOUT", "8"))
MAX_BYTES = int(os.environ.get("DRHOUSE_EXT_MAX_BYTES", str(5_000_000)))
# After a timeout / unreachable host, stop hammering it for a while. Keeps an
# offline demo responsive instead of waiting the full timeout on every click.
OFFLINE_COOLDOWN = float(os.environ.get("DRHOUSE_EXT_OFFLINE_COOLDOWN", "45"))
USER_AGENT = "DrHouse-Hackathon/1.0 (non-commercial research prototype)"


class HttpError(Exception):
    def __init__(self, kind: str, message: str, status: int | None = None, retry_after: float | None = None):
        super().__init__(message)
        self.kind = kind  # "timeout" | "http" | "rate_limited" | "too_large" | "untrusted_host" | "network"
        self.status = status
        self.retry_after = retry_after


_cache: dict[str, tuple[float, bytes]] = {}
_offline_until: dict[str, float] = {}


@lru_cache(maxsize=1)
def tls_context() -> ssl.SSLContext:
    """Verified TLS. Some Python installations (macOS) ship without root certificates."""
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return context


def _open(request, timeout):
    return urllib.request.urlopen(request, timeout=timeout, context=tls_context())


def get(url: str, ttl: float = 900.0, retries: int = 1, opener=None) -> tuple[bytes, bool]:
    """Return (body, from_cache). Raises HttpError. `opener` is injectable for tests."""
    host = urlsplit(url).hostname or ""
    if urlsplit(url).scheme != "https" or host not in TRUSTED_HOSTS:
        raise HttpError("untrusted_host", f"host not allowed: {host}")
    hit = _cache.get(url)
    if hit and time.time() - hit[0] < ttl:
        return hit[1], True
    now = time.time()
    if _offline_until.get(host, 0.0) > now:
        raise HttpError("network", f"{host}: zdroj bol pred chvíľou nedostupný (sieť)")
    open_ = opener or _open
    attempt = 0
    while True:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with open_(req, timeout=TIMEOUT) as r:
                body = r.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise HttpError("too_large", f"response larger than {MAX_BYTES} bytes")
            _cache[url] = (time.time(), body)
            return body, False
        except urllib.error.HTTPError as e:
            if e.code == 429:
                ra = e.headers.get("Retry-After") if e.headers else None
                wait = float(ra) if ra and str(ra).isdigit() else None
                if attempt < retries and wait is not None and wait <= 10:
                    attempt += 1
                    time.sleep(wait)
                    continue
                raise HttpError("rate_limited", "HTTP 429", 429, wait) from e
            if 500 <= e.code < 600 and attempt < retries:
                attempt += 1
                time.sleep(0.5)
                continue
            raise HttpError("http", f"HTTP {e.code}", e.code) from e
        except HttpError:
            raise
        except (TimeoutError, urllib.error.URLError, OSError) as e:
            # A timeout already spent the whole budget and a dead link will not
            # answer the second time either; retrying only doubles the wait.
            is_timeout = isinstance(e, TimeoutError) or "timed out" in str(e).lower()
            _offline_until[host] = time.time() + OFFLINE_COOLDOWN
            message = (f"{host}: zdroj neodpovedal do časového limitu (timeout)" if is_timeout
                       else f"{host}: zdroj sa nepodarilo spojiť (sieť nedostupná)")
            raise HttpError("timeout" if is_timeout else "network", message) from e


def clear_cache() -> None:
    _cache.clear()
    _offline_until.clear()
