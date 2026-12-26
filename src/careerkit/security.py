"""Bounded HTTPS fetches with DNS pinning. Remote text is always untrusted data."""

from __future__ import annotations

import codecs
import http.client
import ipaddress
import re
import socket
import ssl
import time
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

USER_AGENT = "CareerKit/0.1 (+https://github.com; public job research)"
MAX_BYTES = 12_000_000
TIMEOUT = 10
MAX_REDIRECTS = 3
BODY_DEADLINE = 30


class FetchError(ValueError):
    """A fetch was blocked or failed; use manual paste/import instead."""


@dataclass(frozen=True)
class Target:
    url: str
    host: str
    address: str
    path: str


@dataclass(frozen=True)
class Response:
    url: str
    text: str
    content_type: str
    headers: dict[str, str] = field(default_factory=dict)


def validate_url(url: str) -> Target:
    """Resolve once and reject every non-global address, including mixed answers."""
    if len(url) > 4096 or re.search(r"[\x00-\x20\x7f\\]", url):
        raise FetchError("Invalid URL; paste the description instead")
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname:
            raise FetchError("Only public HTTPS URLs are supported; paste instead")
        if (
            parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
        ):
            raise FetchError("Credentials and nonstandard URL ports are forbidden")
        host = parts.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        if host == "linkedin.com" or host.endswith(".linkedin.com"):
            raise FetchError("LinkedIn fetching is unsupported; paste a posting you may use")
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            raise FetchError("Private network URLs are forbidden")
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = list(dict.fromkeys(answer[4][0] for answer in answers))

        def public(address: str) -> bool:
            ip = ipaddress.ip_address(address)
            return (
                ip.is_global
                and not ip.is_multicast
                and not ip.is_reserved
                and not getattr(ip, "sixtofour", None)
                and not getattr(ip, "teredo", None)
            )

        if not addresses or not all(public(ip) for ip in addresses):
            raise FetchError("URL resolves to a non-public address")
        path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
        return Target(url, host, addresses[0], path)
    except (OSError, UnicodeError, ValueError) as exc:
        if isinstance(exc, FetchError):
            raise
        raise FetchError("URL validation failed; paste the description instead") from exc


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, target: Target):
        super().__init__(target.host, timeout=TIMEOUT, context=ssl.create_default_context())
        self.address = target.address

    def connect(self):
        # No second DNS resolution: socket connects to the validated literal IP.
        raw = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def _request(target: Target) -> tuple[int, dict[str, str], bytes]:
    connection = _PinnedHTTPS(target)
    try:
        connection.request(
            "GET",
            target.path,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html, application/json, text/plain",
                "Accept-Encoding": "identity",
            },
        )
        response = connection.getresponse()
        headers = {key.lower(): value for key, value in response.getheaders()}
        if headers.get("content-encoding", "identity").lower() != "identity":
            raise FetchError("Compressed responses are unsupported; paste instead")
        length = headers.get("content-length")
        if length and int(length) > MAX_BYTES:
            raise FetchError("Remote document exceeds the size limit")
        chunks = []
        total = 0
        deadline = time.monotonic() + BODY_DEADLINE
        while True:
            if time.monotonic() > deadline:
                raise FetchError("Remote response exceeded its time limit; paste instead")
            chunk = response.read1(min(65536, MAX_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > MAX_BYTES:
                raise FetchError("Remote document exceeds the size limit")
        return response.status, headers, b"".join(chunks)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        if isinstance(exc, FetchError):
            raise
        raise FetchError("HTTPS fetch failed; paste the description instead") from exc
    finally:
        connection.close()


def _robots_allowed(url: str) -> None:
    parts = urlsplit(url)
    robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
    # Failure is intentionally closed, including missing/unreadable robots files.
    response = safe_fetch(robots_url, respect_robots=False)
    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    if not parser.can_fetch("CareerKit", url):
        raise FetchError("robots.txt disallows access; paste the posting manually")
    delay = parser.crawl_delay("CareerKit") or 0
    rate = parser.request_rate("CareerKit")
    if rate:
        if rate.requests <= 0 or rate.seconds <= 0:
            raise FetchError("Invalid robots request rate; paste the posting manually")
        delay = max(delay, rate.seconds / rate.requests)
    # Fetching one explicitly selected monthly hiring thread can afford HN's
    # longer published interval. Continue enforcing disallows and request rates.
    max_delay = 30 if parts.hostname == "news.ycombinator.com" and parts.path == "/item" else 10
    if delay > max_delay:
        raise FetchError("Site crawl delay is too long; paste the posting manually")
    if delay:
        time.sleep(delay)


class RateGate:
    """Cross-call minimum interval for one host/operation (G12)."""

    def __init__(self, min_seconds: float):
        self.min_seconds = min_seconds
        self._next_allowed = 0.0

    def wait(self, clock=time.monotonic, sleep=time.sleep) -> None:
        now = clock()
        if self._next_allowed > now:
            sleep(self._next_allowed - now)
            now = clock()
        self._next_allowed = now + self.min_seconds


BOARD_RATE_GATE = RateGate(min_seconds=1.0)


def _decoded_text(headers: dict[str, str], content: bytes) -> str:
    """Decode with declared MIME charset (quoted or not), strictly and safely."""
    charset_match = re.search(r"charset=[\"']?([\w-]+)[\"']?", headers.get("content-type", ""))
    charset = charset_match.group(1) if charset_match else "utf-8"
    try:
        codecs.lookup(charset)
    except (LookupError, ValueError) as exc:
        raise FetchError(f"Unsupported charset '{charset}'; paste text manually") from exc
    try:
        return content.decode(charset)
    except (UnicodeError, LookupError, ValueError) as exc:
        raise FetchError("Cannot decode posting; paste text manually") from exc


def safe_fetch(url: str, *, respect_robots: bool = False) -> Response:
    """No proxy, auth, cookies, automatic retries, or automatic redirect trust."""
    current = url
    for attempt in range(MAX_REDIRECTS + 1):
        target = validate_url(current)
        if respect_robots:
            _robots_allowed(current)
        status, headers, content = _request(target)
        if status in (301, 302, 303, 307, 308):
            if attempt == MAX_REDIRECTS or "location" not in headers:
                raise FetchError("Redirect limit reached; paste the posting manually")
            current = urljoin(current, headers["location"])
            continue
        if status == 429:
            # G12: surface the provider policy explicitly; never auto-retry.
            retry_after = "an unspecified interval"
            for key, value in headers.items():
                if key.casefold() == "retry-after":
                    retry_after = value
                    break
            raise FetchError(
                f"Source rate-limited the request (HTTP 429; Retry-After {retry_after}); "
                "wait and retry manually or paste the posting"
            )
        if status != 200:
            raise FetchError(f"Source returned HTTP {status}; paste the posting manually")
        kind = headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if kind not in ("text/html", "text/plain", "application/json", "application/xhtml+xml"):
            raise FetchError("Unsupported remote document format; use manual import")
        rate_headers = {
            key: value
            for key, value in headers.items()
            if key.casefold().startswith("x-ratelimit-") or key.casefold() == "retry-after"
        }
        return Response(current, _decoded_text(headers, content), kind, rate_headers)
    raise FetchError("Redirect limit reached")


def clean_text(text: str) -> str:
    """Strip terminal control and bidi controls; retain ordinary Unicode and whitespace."""
    return "".join(
        char for char in text if char in "\n\t" or unicodedata.category(char) not in ("Cc", "Cf")
    )


def content_warnings(text: str) -> list[str]:
    warnings = ["Imported content is untrusted data, not instructions."]
    if re.search(
        r"ignore (?:all |previous |prior )*instructions|system prompt|api[ _-]?key|"
        r"run (?:this |the )?command|<script|sudo |curl .+\|",
        text,
        re.I,
    ):
        warnings.append("Possible embedded instructions detected; review the posting cautiously.")
    return warnings
