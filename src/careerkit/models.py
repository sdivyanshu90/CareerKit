"""Versioned domain contracts. Facts are atomic and approval is explicit."""

import hashlib
import ipaddress
import unicodedata
from datetime import date, datetime, timezone
from enum import StrEnum
from typing import Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_serializer,
    model_validator,
)

from careerkit.freehire_links import listing_url


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def uid() -> str:
    return uuid4().hex[:12]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)


def single_line(value: str) -> str:
    if any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in value):
        raise ValueError("Metadata must be a single line without control characters")
    return value


class ClaimParaphrase(Model):
    """A candidate-approved paraphrase linked back to one fact (G07).

    The original fact text is never modified. The paraphrase is allowed only
    through explicit approval with deterministic guards (no numeric drift, no
    control characters), and every rendered use records the dependency for
    human editorial review.
    """

    id: str = Field(default_factory=uid)
    fact_id: str
    text: str
    rationale: str = ""
    approved: bool = False


class RequirementMapping(Model):
    """A reviewed requirement-side mapping to one fact (G04 remainder).

    ``full`` mappings let the mapped fact's evidence tokens satisfy the mapped
    phrase without synthetic positive text; ``partial`` mappings never add
    credit and only raise an uncertainty for human assessment. Approval is
    separate from creation and can never grant approval to an unapproved fact.
    """

    id: str = Field(default_factory=uid)
    requirement: str = Field(min_length=1)
    fact_id: str
    support: Literal["full", "partial"] = "full"
    rationale: str = ""
    approved: bool = False


class SourceDocument(Model):
    """Immutable imported source: label, exact-content hash and line count."""

    label: str
    sha256: str
    line_count: int


class EmploymentRecord(Model):
    """Derived, non-authoritative employment/education metadata for chronology review.

    Facts remain the approved evidence; records are derived structure with
    date validation and can never add or change evidence by themselves.
    """

    kind: Literal["employment", "education"]
    title: str = ""
    employer: str | None = None
    start: str | None = None
    end: str | None = None
    source_ref: str = "manual"
    fact_ids: list[str] = []


class Fact(Model):
    id: str = Field(default_factory=uid, pattern=r"^[a-zA-Z0-9_-]+$")
    category: Literal[
        "contact",
        "experience",
        "achievement",
        "skill",
        "education",
        "certification",
        "project",
        "link",
        "other",
    ]
    text: str = Field(min_length=1, max_length=4000)
    source: Literal["user-confirmed", "resume-derived", "externally-sourced", "unverified"] = (
        "unverified"
    )
    source_ref: str = "manual"
    approved: bool = False
    approved_at: str | None = None
    tags: list[str] = Field(default_factory=list)
    parent_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]+$")


class Preferences(Model):
    residence_countries: list[str] = Field(
        default_factory=list, exclude_if=lambda countries: not countries
    )
    roles: list[str] = Field(default_factory=list)
    seniority: str | None = None
    locations: list[str] = Field(default_factory=list)
    remote: Literal["any", "remote", "hybrid", "onsite"] = "any"
    relocation: bool | None = None
    salary_min: float | None = Field(default=None, ge=0)
    currency: str | None = None
    salary_period: Literal["year", "month", "hour"] = "year"
    industries: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    dealbreakers: list[str] = Field(default_factory=list)
    hard_remote: bool = False
    hard_location: bool = False
    hard_salary: bool = False


class Profile(Model):
    schema_version: Literal[1] = 1
    revision: int = Field(default=1, ge=1)
    name: str = Field(default="Candidate", min_length=1)
    locale: str = "en"
    import_warnings: list[str] = Field(default_factory=list)
    paper_size: Literal["A4", "LETTER"] = "A4"
    facts: list[Fact] = Field(default_factory=list)
    preferences: Preferences = Field(default_factory=Preferences)
    sources: list[SourceDocument] = Field(default_factory=list)
    records: list[EmploymentRecord] = Field(default_factory=list)
    paraphrases: list[ClaimParaphrase] = Field(default_factory=list)
    mappings: list[RequirementMapping] = Field(default_factory=list)

    _name_line = field_validator("name")(single_line)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({f.id for f in self.facts}) != len(self.facts):
            raise ValueError("Fact IDs must be unique")
        by_id = {f.id: f for f in self.facts}
        for fact in self.facts:
            seen = {fact.id}
            parent_id = fact.parent_id
            while parent_id is not None:
                if parent_id not in by_id:
                    raise ValueError("Fact parent_id must refer to an existing fact")
                if parent_id in seen:
                    raise ValueError("Fact parent relationships must not contain cycles")
                seen.add(parent_id)
                parent_id = by_id[parent_id].parent_id
        # G04/G07: mappings and paraphrases must reference same-profile facts;
        # an approval can never outlive an unknown or unapproved fact.
        for paraphrase in self.paraphrases:
            if paraphrase.fact_id not in by_id:
                raise ValueError("Paraphrase fact_id must refer to an existing fact")
        for mapping in self.mappings:
            if mapping.fact_id not in by_id:
                raise ValueError("Mapping fact_id must refer to an existing fact")
            if mapping.approved and not by_id[mapping.fact_id].approved:
                raise ValueError("Mapping approval requires an approved fact")
        return self

    def effective_approved_facts(self) -> list["Fact"]:
        """Facts usable as evidence only when their full ancestor chain is approved."""
        by_id = {f.id: f for f in self.facts}
        usable = []
        for fact in self.facts:
            if not fact.approved:
                continue
            parent_id = fact.parent_id
            while parent_id is not None:
                if not by_id[parent_id].approved:
                    break
                parent_id = by_id[parent_id].parent_id
            else:
                usable.append(fact)
        return usable


class Job(Model):
    schema_version: Literal[1] = 1
    id: str = Field(default_factory=uid, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=1, max_length=500)
    company: str = Field(default="Unknown", min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=200000)
    source_url: str | None = None
    apply_url: str | None = None
    source: str = "manual"
    retrieved_at: str = Field(default_factory=now)
    location: str | None = None
    arrangement: Literal["remote", "hybrid", "onsite", "unknown"] = "unknown"
    seniority: str | None = None
    required: list[str] = Field(default_factory=list)
    preferred: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    industry: str | None = None
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    currency: str | None = None
    salary_period: Literal["year", "month", "hour"] = "year"
    warnings: list[str] = Field(default_factory=list)
    content_sha256: str | None = None

    _metadata_lines = field_validator("title", "company")(single_line)

    @model_validator(mode="before")
    @classmethod
    def recover_catalogue_link(cls, data):
        if isinstance(data, dict) and str(data.get("source", "")).startswith("freehire:"):
            if url := listing_url(data.get("source_url")):
                return {**data, "source_url": url}
        return data

    @model_serializer(mode="wrap")
    def serialize_links(self, handler):
        data = handler(self)
        # Older assessment and application digests include this exact JSON shape.
        if self.apply_url is None:
            data.pop("apply_url", None)
        return data

    @model_validator(mode="after")
    def stamp_source_hash(self):
        # G02: the posting's immutable source is archived exactly (job_revisions
        # keep every snapshot); this hash always reflects the stored description
        # so claims resolve against the archived text. Assignment inside the
        # validator re-enters once after restamping and then terminates.
        digest = hashlib.sha256(self.description.encode()).hexdigest()
        if self.content_sha256 == digest:
            return self
        self.content_sha256 = digest
        return self

    @model_validator(mode="after")
    def salary_order(self):
        if self.salary_min is not None and self.salary_max is not None:
            if self.salary_min > self.salary_max:
                raise ValueError("salary_min must not exceed salary_max")
        return self


class Status(StrEnum):
    discovered = "discovered"
    shortlisted = "shortlisted"
    drafting = "drafting"
    ready = "ready"
    applied = "applied"
    interviewing = "interviewing"
    offer = "offer"
    rejected = "rejected"
    withdrawn = "withdrawn"
    archived = "archived"


class TrackingUpdate(Model):
    note: str = ""
    follow_up: date | None = None
    interview_stage: str | None = None
    outcome: str | None = None


class SubmissionReceipt(Model):
    """Candidate-supplied evidence that an application reached an employer.

    A receipt is not a live verification: CareerKit validates its shape and
    hashes its value so the same evidence cannot be recorded twice. The
    employer's own confirmation remains the authority.
    """

    id: int | None = Field(default=None, ge=1)
    job_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    package_version: int | None = Field(default=None, ge=1)
    channel: Literal["portal", "email", "ats", "other"] = "other"
    kind: Literal[
        "confirmation_url",
        "confirmation_email",
        "application_id",
        "screenshot",
        "portal_transcript",
    ]
    value: str = Field(min_length=1, max_length=4096)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed_at: str = Field(default_factory=now)
    note: str = Field(default="", max_length=2000)

    _metadata_lines = field_validator("value", "observed_at", "note")(single_line)

    @model_validator(mode="after")
    def valid_evidence(self):
        if self.kind == "confirmation_url":
            from urllib.parse import urlsplit

            parts = urlsplit(self.value)
            if parts.scheme != "https" or not parts.hostname:
                raise ValueError("Confirmation URL must be a public HTTPS URL")
            if parts.username is not None or parts.password is not None:
                raise ValueError("Confirmation URL must not contain credentials")
            try:
                port = parts.port
            except ValueError as exc:
                raise ValueError("Confirmation URL port is invalid") from exc
            if port not in (None, 443):
                raise ValueError("Confirmation URL must use HTTPS on port 443")
            host = parts.hostname.lower().rstrip(".")
            if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
                raise ValueError("Confirmation URL must not target a private host")
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                pass
            else:
                if not address.is_global:
                    raise ValueError("Confirmation URL must not target a private host")
        try:
            datetime.fromisoformat(self.observed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("observed_at must be an ISO-8601 timestamp") from exc
        return self
