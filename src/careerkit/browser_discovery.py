"""Bounded, opt-in handoff contracts for an externally configured browser MCP.

This module never pairs or drives a browser. The calling client must enforce its
read-only and network policy; recorded counters are observations, not enforcement.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from careerkit.security import clean_text, validate_url
from careerkit.storage import Store, write_private

FIELDS = {"role_id", "open_status", "remote", "sponsorship", "upload_available", "required_labels"}
MAX_CALLS = 6
MAX_SECONDS = 60
MAX_RESULT_BYTES = 12_000


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal[
        "role_id", "open_status", "remote", "sponsorship", "upload_available", "required_labels"
    ]
    value: str = Field(min_length=1, max_length=400)
    evidence: str = Field(min_length=1, max_length=600)

    @field_validator("value", "evidence")
    @classmethod
    def safe_text(cls, value):
        if value != clean_text(value):
            raise ValueError("Observation contains hidden controls")
        return value


class BrowseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    canonical_url: str = Field(max_length=2048)
    outcome: Literal["observed", "restricted", "closed", "uncertain"]
    observations: list[Observation] = Field(default_factory=list, max_length=6)
    uncertainty: str = Field(default="", max_length=600)
    tool_calls: int = Field(ge=0, le=MAX_CALLS)
    elapsed_seconds: float = Field(ge=0, le=MAX_SECONDS, allow_inf_nan=False)

    @field_validator("uncertainty")
    @classmethod
    def safe_text(cls, value):
        if value != clean_text(value):
            raise ValueError("Observation contains hidden controls")
        return value


def _origin(url: str) -> str:
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
    ):
        raise ValueError("Browse destinations require public HTTPS without credentials")
    return f"https://{parts.hostname.lower().rstrip('.')}"


def create_plan(
    store: Store,
    job_id: str,
    origins: list[str],
    fields: list[str],
    reason: str,
    reviewed_url: str | None = None,
) -> dict:
    """Create a private handoff only for explicit, validated public origins."""
    job = store.job(job_id)
    if not job.source_url:
        raise ValueError("Posting has no source URL")
    if not origins or len(origins) > 3:
        raise ValueError("Specify one to three reviewed public origins")
    allowed = []
    for url in origins:
        origin = _origin(url)
        if url.rstrip("/") != origin:
            raise ValueError("An allowed origin must contain only https://hostname")
        validate_url(origin)
        allowed.append(origin)
    validate_url(job.source_url)
    target = reviewed_url or job.source_url
    if len(target) > 2048:
        raise ValueError("Browse target URL exceeds the 2048-character observation limit")
    validate_url(target)
    if _origin(target) not in allowed:
        raise ValueError("Posting origin is not in the reviewed allowlist")
    if not fields or len(fields) > 6 or len(set(fields)) != len(fields) or set(fields) - FIELDS:
        raise ValueError("Choose unique supported discovery fields")
    if not reason.strip() or len(reason) > 300 or reason != clean_text(reason):
        raise ValueError("Supply a short, control-free reason for browser fallback")
    now = datetime.now(timezone.utc)
    plan = {
        "schema_version": 1,
        "request_id": uuid4().hex,
        "job_id": job.id,
        "integration": "opencode-browse-handoff",
        "state": "pending",
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=15)).isoformat(),
        "url": target,
        "source_url": job.source_url,
        "explicit_target_review": reviewed_url is not None,
        "allowed_origins": sorted(set(allowed)),
        "fields": fields,
        "reason": reason,
        "limits": {"tool_calls": MAX_CALLS, "elapsed_seconds": MAX_SECONDS, "navigations": 1},
        "execution_requirements": [
            "Use a dedicated browser profile with no personal sessions.",
            "Verify MCP handshake and actual tool schemas; do not infer readiness from a shell executable.",
            "Enforce destination restrictions outside the model, including redirects and subrequests.",
            "Read the selected public job region only; no typing, uploads, submissions, login or CAPTCHA bypass.",
            "Stop on access restrictions, ambiguity or exhausted budget; record uncertainty once.",
            "Return only requested evidence; exclude field values, cookies, screenshots, traffic and raw DOM.",
        ],
        "enforcement": "External client required; this file does not sandbox a live browser.",
        "privacy": "No candidate profile or application materials included.",
    }
    write_private(
        store.root / "browser-discovery" / f"{plan['request_id']}.json", json.dumps(plan, indent=2)
    )
    return plan


def record_result(store: Store, path: Path) -> dict:
    """Validate a client-provided result; never treat browser evidence as approved facts."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_RESULT_BYTES:
        raise ValueError("Choose a regular observation JSON file under 12 KB")
    try:
        result = BrowseResult.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise ValueError(
            "Invalid browser observation schema; remove extra fields and check limits"
        ) from exc
    plan_path = store.root / "browser-discovery" / f"{result.request_id}.json"
    if plan_path.is_symlink() or not plan_path.is_file():
        raise ValueError("Unknown browser request")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["state"] != "pending":
        raise ValueError("Browser request already recorded")
    if datetime.now(timezone.utc) > datetime.fromisoformat(plan["expires_at"]):
        raise ValueError("Browser request expired; review the source before creating another")
    if _origin(result.canonical_url) not in plan["allowed_origins"]:
        raise ValueError("Observed destination is outside the reviewed origins")
    if result.canonical_url != plan["url"]:
        raise ValueError(
            "Observed URL differs from the planned requisition; review the target and create a new plan"
        )
    validate_url(result.canonical_url)
    observed = [o.field for o in result.observations]
    if len(set(observed)) != len(observed) or set(observed) - set(plan["fields"]):
        raise ValueError("Result contains duplicate or unrequested fields")
    if result.outcome == "observed" and not observed:
        raise ValueError("Observed result must include evidence")
    if result.outcome != "observed" and not result.uncertainty.strip():
        raise ValueError("A stopped result must explain its uncertainty")
    stored = {
        **plan,
        "state": "recorded",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "result": result.model_dump(),
        "trust": "Untrusted external observation; inspect before correcting posting fields.",
    }
    # Atomic file replacement, with competing writers serialized by the same local DB.
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if json.loads(plan_path.read_text(encoding="utf-8"))["state"] != "pending":
            raise ValueError("Browser request already recorded")
        write_private(plan_path, json.dumps(stored, indent=2))
    return stored
