"""Resolve link fields from the public FreeHire catalogue without network access."""

import re
from urllib.parse import urlsplit

LISTING_PREFIX = "https://freehire.me/jobs/"
_SLUG = re.compile(r"[a-zA-Z0-9_-]{1,300}")


def listing_url(slug: object) -> str | None:
    if isinstance(slug, str) and _SLUG.fullmatch(slug):
        return LISTING_PREFIX + slug
    return None


def _public_link(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 4096 or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return None
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        if (
            parts.scheme != "https"
            or parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
            or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]*", host)
            or host.endswith((".local", ".internal", ".localhost"))
        ):
            return None
    except (UnicodeError, ValueError):
        return None
    return value


def posting_links(row: dict) -> tuple[str | None, str | None]:
    """The catalogue's own page identifies a job even when it withholds original links."""
    slug = row.get("public_slug")
    catalogue = listing_url(slug)
    application = _public_link(row.get("url"))
    source = _public_link(row.get("source_url")) or application or catalogue
    redirect = row.get("apply_url")
    if catalogue and isinstance(redirect, str):
        if redirect.startswith("/api/v1/go/"):
            redirect = "https://freehire.me" + redirect
        if _public_link(redirect):
            parts = urlsplit(redirect)
            if parts.netloc.lower() == "freehire.me" and parts.path == f"/api/v1/go/{slug}":
                application = application or redirect
    if row.get("direct_apply") is True:
        application = application or catalogue
    return source, application
