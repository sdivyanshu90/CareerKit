"""Build and hash candidate-supplied application receipts.

A receipt records evidence the candidate already has. It never fetches the
confirmation URL, reads employer mail, or treats a receipt as a live proof.
"""

from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from careerkit.models import SubmissionReceipt, now

KINDS = {
    "confirmation_url",
    "confirmation_email",
    "application_id",
    "screenshot",
    "portal_transcript",
}
CHANNELS = {"portal", "email", "ats", "other"}
MAX_EVIDENCE_FILE = 20 * 1024 * 1024


def _private_host(host: str) -> bool:
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not address.is_global


def canonical_receipt_url(value: str) -> str:
    """Normalize a confirmation URL and reject credentials/private targets."""
    text = value.strip()
    if len(text) > 2048:
        raise ValueError("Confirmation URL is too long")
    parts = urlsplit(text)
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise ValueError("Confirmation URL must be a public HTTPS URL")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Confirmation URL must not contain credentials")
    try:
        host = parts.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        port = parts.port
    except (UnicodeError, ValueError) as exc:
        raise ValueError("Confirmation URL host is invalid") from exc
    if _private_host(host):
        raise ValueError("Confirmation URL must not target a private host")
    if port not in (None, 443):
        raise ValueError("Confirmation URL must use HTTPS on port 443")
    return urlunsplit(("https", host, parts.path or "/", parts.query, ""))


def _observed_timestamp(value: str | None) -> str:
    if value is None or not value.strip():
        return now()
    text = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        text += "T00:00:00+00:00"
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("observed_at must be an ISO-8601 date or timestamp") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def _evidence_file(path: Path) -> bytes:
    selected = Path(path).expanduser().absolute()
    if selected.is_symlink() or not selected.is_file():
        raise ValueError("Evidence must be a regular local file, not a symlink")
    if selected.stat().st_size > MAX_EVIDENCE_FILE:
        raise ValueError("Evidence file exceeds the 20 MiB limit")
    data = selected.read_bytes()
    if not data:
        raise ValueError("Evidence file is empty")
    return data


def build_receipt(
    *,
    job_id: str,
    kind: str,
    value: str | None = None,
    channel: str = "other",
    note: str = "",
    observed_at: str | None = None,
    package_version: int | None = None,
    file_path: Path | None = None,
) -> SubmissionReceipt:
    """Validate and hash one receipt without storing private file contents."""
    if kind not in KINDS:
        raise ValueError(f"Receipt kind must be one of {', '.join(sorted(KINDS))}")
    if channel not in CHANNELS:
        raise ValueError("Receipt channel must be portal, email, ats or other")

    if kind in {"screenshot", "portal_transcript"}:
        if file_path is None:
            raise ValueError(f"{kind} receipts require --file")
        data = _evidence_file(file_path)
        stored_value = (value or "").strip()
        if kind == "portal_transcript":
            if channel not in {"portal", "ats"}:
                raise ValueError("A portal transcript requires a portal or ats channel")
            if not stored_value or stored_value not in data.decode("utf-8"):
                raise ValueError("Provide an exact acknowledgement excerpt from the transcript")
        else:
            stored_value = stored_value or Path(file_path).name
        digest = sha256(data).hexdigest()
    else:
        if file_path is not None:
            raise ValueError("--file is only valid for screenshot or portal_transcript receipts")
        if value is None or not value.strip():
            raise ValueError("This receipt kind requires --value")
        stored_value = (
            canonical_receipt_url(value) if kind == "confirmation_url" else " ".join(value.split())
        )
        digest = sha256(stored_value.encode("utf-8")).hexdigest()

    return SubmissionReceipt(
        job_id=job_id,
        package_version=package_version,
        channel=channel,
        kind=kind,
        value=stored_value,
        sha256=digest,
        observed_at=_observed_timestamp(observed_at),
        note=note.strip(),
    )
