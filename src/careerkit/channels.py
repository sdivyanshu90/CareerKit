"""Bounded public employer-lead discovery; listings are not verified job openings.

Only the selected publisher page is fetched. Every request uses the robots-aware
safe fetch boundary. Directory company profiles remain leads for explicit review;
no candidate information, applications, messages, or browser session is used.
"""

import ipaddress
import re
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from careerkit.models import now
from careerkit.security import FetchError, clean_text, safe_fetch

MAX_LEADS = 50
MAX_ELEMENTS = 20_000
CHANNELS = {
    "hn": ("news.ycombinator.com", "/item"),
    "yc-india": ("www.ycombinator.com", "/companies/location/india"),
    "tokyodev": ("www.tokyodev.com", "/companies"),
    "tokyodev-abroad": ("www.tokyodev.com", "/jobs/apply-from-abroad"),
    "japan-dev": ("japan-dev.com", "/companies"),
}
_ATS = {
    "jobs.lever.co",
    "jobs.eu.lever.co",
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "jobs.ashbyhq.com",
}
_EXCLUDED = {
    "linkedin.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "github.com",
    "youtube.com",
    "reddit.com",
    "news.ycombinator.com",
}
_MONTHLY_HIRING = re.compile(
    r"Ask HN:\s*Who is hiring\?\s*\((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}\)",
    re.I,
)


def validate_channel_url(channel: str, url: str) -> None:
    """Accept a specific supported directory or monthly HN item, never arbitrary URLs."""
    if channel not in CHANNELS:
        raise ValueError("Supported channels: hn, yc-india, tokyodev, tokyodev-abroad, japan-dev")
    try:
        parts = urlsplit(url)
        host, path = CHANNELS[channel]
        if (
            parts.scheme != "https"
            or parts.hostname != host
            or parts.port not in (None, 443)
            or parts.username
            or parts.password
            or parts.path.rstrip("/") != path
            or parts.fragment
        ):
            raise ValueError("Use the channel's supported public HTTPS directory URL")
        query = parse_qs(parts.query, keep_blank_values=True)
        if channel == "hn":
            if (
                set(query) != {"id"}
                or len(query["id"]) != 1
                or not re.fullmatch(r"[1-9]\d{0,11}", query["id"][0])
            ):
                raise ValueError("HN requires one explicit monthly hiring thread item?id=NUMBER")
        elif parts.query:
            raise ValueError("Directory queries are unsupported; use the canonical directory URL")
    except (TypeError, AttributeError) as exc:
        raise ValueError("Use a valid channel URL") from exc


def _safe_link(value: str, source: str) -> str | None:
    """Reject obvious unsafe link syntax; returned leads are never fetched here."""
    if len(value) > 2048 or value != clean_text(value) or re.search(r"[\s\\]", value):
        return None
    try:
        url = urljoin(source, value)
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().rstrip(".")
        if (
            parts.scheme != "https"
            or not host
            or parts.username
            or parts.password
            or parts.port not in (None, 443)
        ):
            return None
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            return None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            if not address.is_global or address.is_multicast or address.is_reserved:
                return None
        return urlunsplit(("https", parts.netloc.lower(), parts.path, parts.query, ""))
    except ValueError:
        return None


def _visible_page(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    if len(soup.find_all(True, limit=MAX_ELEMENTS + 1)) > MAX_ELEMENTS:
        raise FetchError("Directory exceeds the inspection limit; select employer links manually")
    for node in reversed(soup.find_all(True)):
        style = str(node.get("style", ""))
        if (
            node.name in {"script", "style", "iframe", "object", "noscript"}
            or node.has_attr("hidden")
            or node.get("aria-hidden") == "true"
            or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", style, re.I)
        ):
            node.decompose()
    return soup


def discover_channel(channel: str, url: str) -> list[dict]:
    """Return at most 50 sourced employer leads from one permitted publisher page.

    Valid inputs are CHANNELS' exact HTTPS directories, or an explicit HN item URL.
    HN additionally requires a visible monthly 'Who is hiring?' title. Robots/access
    failures raise FetchError with manual fallback; no alternative route is attempted.
    """
    validate_channel_url(channel, url)
    try:
        response = safe_fetch(url, respect_robots=True)
    except FetchError as exc:
        raise FetchError(
            "Channel unavailable or restricted. Open the publisher manually and import a permitted employer posting URL."
        ) from exc
    validate_channel_url(channel, response.url)
    if response.content_type not in {"text/html", "application/xhtml+xml"}:
        raise FetchError("Channel returned non-HTML content; choose employer links manually")
    return parse_channel_html(channel, response.url, response.text, acquisition="public_fetch")


def parse_channel_html(
    channel: str, url: str, html: str, *, acquisition: str = "manual_html"
) -> list[dict]:
    """Parse explicitly supplied HTML without network or local file access.

    Manual exports are unverified user-supplied source content, never evidence that
    CareerKit fetched the source. Only the caller reads an explicitly selected file.
    """
    validate_channel_url(channel, url)
    if acquisition not in {"manual_html", "public_fetch"}:
        raise ValueError("Unsupported channel acquisition mode")
    if len(html.encode("utf-8")) > 2_000_000:
        raise FetchError("Channel HTML exceeds 2 MB; select employer links manually")
    soup = _visible_page(html)
    if channel == "hn":
        heading = soup.select_one(".titleline") or soup.find("title")
        if not heading or not _MONTHLY_HIRING.search(heading.get_text(" ", strip=True)):
            raise FetchError(
                "HN page is not an identifiable monthly hiring thread; choose its exact URL"
            )
        roots = []
        for comment in soup.select("tr.comtr"):
            indent = comment.select_one(".ind img")
            if indent is not None and str(indent.get("width")) == "0":
                body = comment.select_one(".commtext")
                if body is not None:
                    roots.append(body)
    else:
        roots = [soup.find("main") or soup]
    leads, seen = [], set()
    fetched = now()
    source_host = CHANNELS[channel][0]
    for root in roots:
        for anchor in root.find_all("a", href=True):
            target = _safe_link(str(anchor["href"]), url)
            if not target or target in seen:
                continue
            parts = urlsplit(target)
            if channel == "hn":
                host = parts.hostname or ""
                if any(host == bad or host.endswith("." + bad) for bad in _EXCLUDED):
                    continue
                if host not in _ATS and not re.search(
                    r"(?:^|/)(?:careers?|jobs?|join-us|openings?|positions?)(?:/|$)",
                    parts.path,
                    re.I,
                ):
                    continue
                title = anchor.get_text(" ", strip=True) or host
                kind = "employer_careers_link"
            else:
                if parts.hostname != source_host or parts.query:
                    continue
                path_pattern = (
                    r"/companies/[a-zA-Z0-9_-]+/jobs/[a-zA-Z0-9_-]+/?"
                    if channel == "tokyodev-abroad"
                    else r"/companies/[a-zA-Z0-9_-]+/?"
                )
                eligible = re.fullmatch(path_pattern, parts.path)
                if not eligible:
                    continue
                title = anchor.get_text(" ", strip=True)
                if not title or re.fullmatch(
                    r"(?:view )?\d+ (?:open |active )?jobs?(?:.*)?", title, re.I
                ):
                    continue
                kind = (
                    "publisher_overseas_posting"
                    if channel == "tokyodev-abroad"
                    else "publisher_company_profile"
                )
            title = " ".join(clean_text(title).split())[:200]
            seen.add(target)
            leads.append(
                {
                    "url": target,
                    "title": title,
                    "channel": channel,
                    "source_url": url,
                    "acquisition": acquisition,
                    "retrieved_at": fetched,
                    "kind": kind,
                    "verified_opening": False,
                    "next_action": "Review employer identity, official careers destination and current eligibility before importing a job.",
                }
            )
            if len(leads) == MAX_LEADS:
                return leads
    if not leads:
        raise FetchError(
            "No recognizable employer links in the permitted page; select official employer links manually"
        )
    return leads
