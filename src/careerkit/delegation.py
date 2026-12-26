"""Local, opt-in campaign scope. Matching a rule does not submit a form."""

import json
import re
import stat
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, AwareDatetime, ConfigDict, Field, field_validator

from careerkit.models import Job, Model, Profile, single_line
from careerkit.portal import canonical_digest, origin
from careerkit.storage import Store, write_private

_FILENAME = "delegation.json"
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_PATH = re.compile(r"(?:/[a-zA-Z0-9._~-]+)+/?")
_SHARED = {
    "jobs.ashbyhq.com",
    "jobs.lever.co",
    "jobs.eu.lever.co",
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "apply.workable.com",
    "jobs.smartrecruiters.com",
}


def _url(value: str) -> str:
    """Compare exact origins and literal path segments. No network or DNS lookup."""
    if len(value) > 4096 or re.search(r"[\x00-\x20\x7f\\%?#*]", value):
        raise ValueError("Use literal HTTPS paths without query, fragment or escapes")
    base = origin(value)
    parts = urlsplit(value)
    host = parts.hostname or ""
    if (
        not _HOST.fullmatch(host)
        or parts.netloc.lower() not in {host, f"{host}:443"}
        or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa"))
        or host == "linkedin.com"
        or host.endswith(".linkedin.com")
        or not _PATH.fullmatch(parts.path)
        or any(segment in {".", ".."} for segment in parts.path.split("/"))
    ):
        raise ValueError("Use a public HTTPS employer URL with a specific path")
    tenant = parts.path.split("/")[1].casefold()
    if host in _SHARED and tenant in {"embed", "jobs", "apply", "api", "j", "search", "v1"}:
        raise ValueError("A shared job board requires an employer-specific path")
    return base + parts.path.rstrip("/")


def _literal(value: str) -> str:
    text = single_line(value).strip()
    if not text or "*" in text:
        raise ValueError("A nonempty literal without wildcards is required")
    return text


def _key(value: str) -> str:
    return unicodedata.normalize("NFC", " ".join(value.split())).casefold()


LiteralText = Annotated[str, Field(max_length=2048), AfterValidator(_literal)]


class Rule(Model):
    model_config = ConfigDict(strict=True)

    company: LiteralText
    titles: list[LiteralText] = Field(min_length=1)
    locations: list[LiteralText] = Field(min_length=1)
    url_prefix: str
    confirmation_selector: LiteralText
    confirmation_text: LiteralText

    _validate_prefix = field_validator("url_prefix")(_url)


class Permit(Model):
    model_config = ConfigDict(strict=True)

    profile_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    expires_at: AwareDatetime
    min_score: float = Field(default=70.0, ge=0, le=100)
    max_attempts: int = Field(ge=1)
    rules: list[Rule] = Field(min_length=1)

    @field_validator("expires_at", mode="before")
    @classmethod
    def explicit_timezone(cls, value):
        return datetime.fromisoformat(value) if isinstance(value, str) else value

    def digest(self) -> str:
        return canonical_digest(self.model_dump(mode="json"))

    def _check(self, profile: Profile) -> None:
        if self.expires_at <= datetime.now(UTC):
            raise ValueError("Campaign permit has expired")
        if self.profile_sha256 != canonical_digest(profile.model_dump(mode="json")):
            raise ValueError("Profile changed since the campaign permit was installed")

    def match(self, profile: Profile, job: Job, score: float) -> Rule:
        self._check(profile)
        if type(score) not in (int, float) or not self.min_score <= score <= 100:
            raise ValueError("Score outside the permitted range")
        url = _url(job.apply_url or job.source_url or "")
        matches = [
            rule
            for rule in self.rules
            if _key(job.company) == _key(rule.company)
            and _key(job.title) in map(_key, rule.titles)
            and _key(job.location or "") in map(_key, rule.locations)
            and (url == rule.url_prefix or url.startswith(rule.url_prefix + "/"))
        ]
        if len(matches) != 1:
            raise ValueError("Expected exactly one matching employer, role, location and URL rule")
        return matches[0]


def _regular(path: Path) -> Path:
    path = path.expanduser().absolute()
    if any(item.is_symlink() for item in (path, *path.parents)):
        raise ValueError("Permit paths cannot use symlinks")
    if path.exists():
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1_048_576:
            raise ValueError("Choose a regular permit file up to 1 MiB")
    return path


def _unique_keys(pairs: list[tuple]) -> dict:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate permit keys are ambiguous")
    return data


def install(store: Store, path: Path) -> Permit:
    data = json.loads(_regular(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    if not isinstance(data, dict) or "profile_sha256" in data:
        raise ValueError("Provide a permit object without profile_sha256")
    profile = store.profile()
    data["profile_sha256"] = canonical_digest(profile.model_dump(mode="json"))
    permit = Permit.model_validate(data)
    permit._check(profile)
    write_private(_regular(store.root / _FILENAME), permit.model_dump_json())
    return permit


def load(store: Store) -> Permit:
    path = _regular(store.root / _FILENAME)
    if not path.exists():
        raise ValueError("No campaign permit is installed")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    permit = Permit.model_validate(data)
    permit._check(store.profile())
    return permit


def revoke(store: Store) -> None:
    _regular(store.root / _FILENAME).unlink(missing_ok=True)
