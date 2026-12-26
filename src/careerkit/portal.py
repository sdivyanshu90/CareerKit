"""Approval-bound portal submission plans and attempt history.

This module contains no browser automation. It validates exactly what may be
filled or submitted and keeps credentials and other secrets out of plans/logs.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field, model_validator

from careerkit.applications import digest, review, verify_export
from careerkit.models import Model, Status, now
from careerkit.profile import contact_keys
from careerkit.security import validate_url
from careerkit.storage import Store

WORKFLOW = "portal-submission-v1"
EMAIL = re.compile(r"[\w.!#$%&'*+/=?^_`{|}~-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(r"https://[^\s|<>]+")
ATTESTATION = re.compile(
    r"attest|consent|authoriz|eligib|salary|visa|sponsor|agree|accept|certif|accurate|true and correct",
    re.I,
)
SECRET_LABEL = re.compile(
    r"\b(password|passcode|otp|one[ -]?time (?:code|password)|"
    r"(?:verification|authentication|security|login) code)\b",
    re.I,
)


def canonical_digest(value) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def origin(url: str) -> str:
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.port not in (None, 443)
    ):
        raise ValueError("Portal URLs must use public HTTPS on port 443 without credentials")
    return f"https://{parts.hostname.lower().rstrip('.')}"


class Option(Model):
    # Country selectors commonly start with an empty placeholder option.
    value: str = Field(max_length=2048)
    label: str = Field(max_length=2048)


class FormField(Model):
    key: str = Field(min_length=1, max_length=512)
    label: str = Field(min_length=1, max_length=2048)
    type: str = Field(min_length=1, max_length=64)
    required: bool = False
    selector: str = Field(min_length=1, max_length=1024)
    name: str | None = Field(default=None, max_length=1024)
    option_value: str | None = Field(default=None, max_length=2048)
    options: list[Option] = Field(default_factory=list, max_length=512)
    group: str | None = Field(default=None, max_length=512)


class FormAction(Model):
    selector: str = Field(min_length=1, max_length=1024)
    label: str = Field(min_length=1, max_length=2048)
    type: str = Field(default="button", max_length=64)
    destination: str | None = Field(default=None, max_length=4096)
    method: str | None = Field(default=None, max_length=16)


class FormDescriptor(Model):
    schema_version: Literal[1] = 1
    url: str = Field(min_length=1, max_length=4096)
    form_count: int = Field(ge=0, le=100)
    fields: list[FormField] = Field(max_length=200)
    actions: list[FormAction] = Field(max_length=100)


class Source(Model):
    kind: Literal["fact", "profile", "file", "candidate", "secret", "blank"]
    fact_id: str | None = Field(default=None, max_length=128)
    transform: Literal["text", "email", "phone", "url", "boolean"] = "text"
    field: Literal["name"] | None = None
    path: str | None = Field(default=None, max_length=4096)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    value: str | None = Field(default=None, max_length=4096)
    note: str | None = Field(default=None, max_length=2000)
    approved: bool = False
    prompt: str | None = Field(default=None, max_length=512)

    @model_validator(mode="after")
    def valid_source(self):
        common = {
            "fact": {"fact_id"},
            "profile": {"field"},
            "file": {"path", "sha256"},
            "candidate": {"value", "note"},
            "secret": {"prompt"},
            "blank": set(),
        }[self.kind]
        present = {
            name
            for name in ("fact_id", "field", "path", "sha256", "value", "note", "prompt")
            if getattr(self, name) is not None
        }
        if present != common:
            raise ValueError(f"Invalid {self.kind} source fields: {sorted(present)}")
        if self.kind == "profile" and self.field != "name":
            raise ValueError("Only the approved profile name can be used")
        if self.kind == "candidate" and (not self.approved or not (self.note or "").strip()):
            raise ValueError("Candidate-supplied values require explicit approval and a note")
        if self.kind == "secret" and self.value is not None:
            raise ValueError("Secrets cannot be stored in a portal plan")
        return self


class PlannedField(FormField):
    source: Source


class Confirmation(Model):
    selector: str = Field(min_length=1, max_length=1024)
    text_contains: str = Field(min_length=1, max_length=2048)


class Wait(Model):
    url: str | None = Field(default=None, max_length=4096)
    selector: str | None = Field(default=None, max_length=1024)
    confirmation: Confirmation | None = None
    observe_seconds: int | None = Field(default=None, ge=5, le=120, strict=True)

    @model_validator(mode="after")
    def exactly_one(self):
        choices = (self.url, self.selector, self.confirmation, self.observe_seconds)
        if sum(value is not None for value in choices) != 1:
            raise ValueError("Each step needs exactly one wait condition")
        return self


class AttachedForm(Model):
    """A second exact, reviewed form state after attaching a verified file."""

    form_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    action: FormAction


class StepPlan(Model):
    url: str = Field(min_length=1, max_length=4096)
    form_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    fields: list[PlannedField] = Field(max_length=200)
    action_selector: str = Field(min_length=1, max_length=1024)
    action: FormAction | None = None
    after_upload: AttachedForm | None = None
    wait: Wait

    @property
    def populated_selector(self) -> str:
        return self.after_upload.action.selector if self.after_upload else self.action_selector

    @property
    def populated_sha256(self) -> str:
        return self.after_upload.form_sha256 if self.after_upload else self.form_sha256


class PortalPlan(Model):
    permit_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    schema_version: Literal[1] = 1
    job_id: str = Field(min_length=1, max_length=128)
    package_version: int = Field(ge=1)
    package_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    export_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    export_directory: str = Field(min_length=1, max_length=4096)
    allowed_urls: list[str] = Field(min_length=1, max_length=100)
    allowed_origins: list[str] = Field(min_length=1, max_length=100)
    origin_note: str | None = Field(default=None, max_length=2000)
    steps: list[StepPlan] = Field(min_length=1, max_length=20)
    created_at: str = Field(default_factory=now)


def descriptor_digest(descriptor: FormDescriptor) -> str:
    return canonical_digest(descriptor.model_dump(mode="json"))


def plan_digest(plan: PortalPlan) -> str:
    data = plan.model_dump(mode="json")
    if plan.permit_sha256 is None:
        del data["permit_sha256"]
    # Keep stored single-state plan hashes stable across the upgrade.
    for step in data["steps"]:
        if step["after_upload"] is None:
            del step["after_upload"]
    return canonical_digest(data)


def _application(store: Store, job_id: str):
    with store.connect() as db:
        row = db.execute(
            "SELECT status,applied_at FROM applications WHERE job_id=?", (job_id,)
        ).fetchone()
    if row is None:
        raise ValueError("Application tracking record is missing")
    return row


def submission_context(
    store: Store,
    job_id: str,
    version: int,
    export_directory: str,
    permit_sha256: str | None = None,
):
    """Bind a plan to the latest approved package and its verified export."""
    package = store.package(job_id, version)
    if store.package(job_id)["version"] != version:
        raise ValueError(
            "A newer package exists; review and approve that version before submission"
        )
    package_sha = digest(package)
    directory = Path(export_directory).absolute()
    expected_parent = (store.root / "applications" / job_id / f"v{version}").absolute()
    if directory.parent != expected_parent or not directory.name.startswith("export-"):
        raise ValueError("Choose the export directory for this exact job and package version")
    if any(path.is_symlink() for path in (directory, *directory.parents)):
        raise ValueError("The export directory must not contain symlinks")
    verification = verify_export(directory)
    if not verification["verified"]:
        raise ValueError(f"Export verification failed: {verification['mismatches']}")
    manifest_bytes = (directory / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest.get("package_sha256") != package_sha:
        raise ValueError("The export manifest belongs to a different package")
    profile = store.profile()
    job = store.job(job_id)
    if not review(package, profile, job)["passed"]:
        raise ValueError("Profile or posting changed; review and approve a new package")
    if permit_sha256 is not None:
        from careerkit.quiet import verify_package

        verify_package(store, package, permit_sha256)
    elif not any(
        item.get("kind") == "human"
        and item.get("passed")
        and item.get("package_sha256") == package_sha
        for item in store.reviews(job_id, version)
    ):
        raise ValueError("Exact package version lacks explicit human approval")
    application = _application(store, job_id)
    if application["applied_at"] or application["status"] not in {
        Status.discovered,
        Status.shortlisted,
        Status.drafting,
        Status.ready,
    }:
        raise ValueError("This opportunity is already submitted or closed")
    if store.receipts(job_id):
        raise ValueError("This opportunity already has a submission receipt")
    return {
        "package": package,
        "package_sha256": package_sha,
        "directory": directory,
        "manifest": manifest,
        "export_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "profile": profile,
        "job": job,
    }


def resolve_source(store: Store, source: Source, context: dict) -> str | None:
    """Resolve approved data; secrets always remain unresolved until runtime."""
    if source.kind in {"secret", "blank"}:
        return None
    if source.kind == "candidate":
        return source.value or ""
    if source.kind == "profile":
        return context["profile"].name
    if source.kind == "file":
        path = Path(source.path or "").absolute()
        directory = context["directory"]
        if path.parent != directory or path.name not in {
            "resume.pdf",
            "cover_letter.pdf",
        }:
            raise ValueError("Uploads must be the approved resume or cover-letter PDF")
        if path.is_symlink() or not path.is_file():
            raise ValueError("Upload must be a regular file in the verified export")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != source.sha256 or context["manifest"]["artifacts"].get(path.name) != actual:
            raise ValueError("Upload hash differs from the verified export manifest")
        return str(path)
    facts = {fact.id: fact for fact in context["profile"].effective_approved_facts()}
    fact = facts.get(source.fact_id or "")
    if fact is None:
        raise ValueError("Form value requires an effective approved fact")
    text = fact.text
    if source.transform == "text":
        return text
    if source.transform == "email":
        values = list(dict.fromkeys(match[0] for match in EMAIL.finditer(text)))
    elif source.transform == "phone":
        values = sorted(
            key.split(":", 1)[1] for key in contact_keys(text) if key.startswith("phone:")
        )
    elif source.transform == "url":
        values = list(dict.fromkeys(match.rstrip('.,);]"') for match in URL.findall(text)))
    else:
        normalized = text.strip().casefold()
        if normalized in {"yes", "true", "approved", "1"}:
            return "true"
        if normalized in {"no", "false", "denied", "0"}:
            return "false"
        raise ValueError("Boolean form values need an explicit yes/no approved fact")
    if len(values) != 1:
        raise ValueError(f"Expected exactly one approved {source.transform} value")
    return values[0]


def build_review(plan: PortalPlan, values: dict[int, dict[str, str | None]]) -> dict:
    steps = []
    attestations = []
    for index, step in enumerate(plan.steps):
        fields = []
        for field in step.fields:
            value = values[index][field.key]
            source = field.source
            if source.kind == "secret":
                displayed = "[hidden runtime input]"
            elif source.kind == "blank":
                displayed = "[leave blank or unchecked]"
            elif source.kind == "file":
                displayed = {"file": Path(source.path or "").name, "sha256": source.sha256}
            else:
                displayed = value
            fields.append(
                {
                    "key": field.key,
                    "label": field.label,
                    "type": field.type,
                    "required": field.required,
                    "value": displayed,
                }
            )
            if ATTESTATION.search(field.label):
                attestations.append({"step": step.url, "label": field.label, "value": displayed})
        steps.append(
            {
                "url": step.url,
                "form_sha256": step.form_sha256,
                "fields": fields,
                "action_selector": step.action_selector,
                "action": step.action.model_dump(mode="json") if step.action else None,
                "wait": step.wait.model_dump(mode="json"),
            }
        )
        if step.after_upload:
            steps[-1]["after_upload"] = step.after_upload.model_dump(mode="json")
    return {
        "job_id": plan.job_id,
        **({"permit_sha256": plan.permit_sha256} if plan.permit_sha256 else {}),
        "package_version": plan.package_version,
        "package_sha256": plan.package_sha256,
        "export_sha256": plan.export_sha256,
        "export_directory": plan.export_directory,
        "allowed_urls": plan.allowed_urls,
        "allowed_origins": plan.allowed_origins,
        "origin_note": plan.origin_note,
        "steps": steps,
        "attestations": attestations,
    }


def review_digest(review_document: dict) -> str:
    return canonical_digest(review_document)


def _validated_urls(
    mapping: dict, descriptors: list[FormDescriptor], validator
) -> tuple[list[str], list[str]]:
    allowed_urls = mapping.get("allowed_urls") or [item.url for item in descriptors]
    if not isinstance(allowed_urls, list) or not allowed_urls or len(allowed_urls) > 100:
        raise ValueError("allowed_urls must be a bounded list")
    for url in allowed_urls:
        if not isinstance(url, str):
            raise ValueError("Every allowed URL must be text")
        validator(url)
        origin(url)
    allowed_urls = list(dict.fromkeys(allowed_urls))
    required_urls = {item.url for item in descriptors}
    for step in mapping.get("steps", []):
        if not isinstance(step, dict):
            raise ValueError("Every mapping step must be a JSON object")
        wait = Wait.model_validate(step.get("wait"))
        if wait.url:
            required_urls.add(wait.url)
    if not required_urls.issubset(set(allowed_urls)):
        raise ValueError("Every form and wait URL must be explicitly allowed")
    derived_origins = {origin(url) for url in allowed_urls}
    allowed_origins = mapping.get("allowed_origins") or sorted(derived_origins)
    if not isinstance(allowed_origins, list) or not allowed_origins or len(allowed_origins) > 100:
        raise ValueError("allowed_origins must be a bounded list")
    if not all(isinstance(item, str) for item in allowed_origins):
        raise ValueError("Every allowed origin must be text")
    allowed_origins = list(dict.fromkeys(allowed_origins))
    if not derived_origins.issubset(set(allowed_origins)):
        raise ValueError("Every allowed URL origin must also be allowed")
    for item in allowed_origins:
        if origin(item + "/") != item:
            raise ValueError("Allowed origins must be normalized HTTPS origins")
        validator(item + "/")
    primary_origin = origin(descriptors[0].url)
    extra_origins = (derived_origins - {primary_origin}) | (set(allowed_origins) - derived_origins)
    if extra_origins and not (mapping.get("origin_note") or "").strip():
        raise ValueError("Additional origins require an explicit candidate origin_note")
    return allowed_urls, allowed_origins


def _attached_form(
    before: FormDescriptor, raw: dict, action: FormAction, fields: list[PlannedField]
) -> AttachedForm:
    """Allow a moved button only when the exact second state was reviewed in advance."""
    after = FormDescriptor.model_validate(raw)
    if not any(f.type == "file" and f.source.kind == "file" for f in fields):
        raise ValueError("An attachment state requires a verified upload")
    if after.url != before.url or after.form_count != 1 or after.fields != before.fields:
        raise ValueError("An upload must preserve the URL, form and exact input fields")
    for descriptor in (before, after):
        if len({a.selector for a in descriptor.actions}) != len(descriptor.actions):
            raise ValueError("Attachment action selectors must be unique")
        matches = [a for a in descriptor.actions if a.label == action.label]
        if (
            len(matches) != 1
            or matches[0].model_copy(update={"selector": action.selector}) != action
        ):
            raise ValueError("An upload must preserve the unique reviewed action and destination")
    return AttachedForm(form_sha256=descriptor_digest(after), action=matches[0])


def build_plan(
    store: Store,
    job_id: str,
    version: int,
    export_directory: str,
    mapping: dict,
    descriptors: list[FormDescriptor],
    *,
    url_validator=None,
    permit_sha256: str | None = None,
) -> dict:
    """Build a reviewable plan without navigating or changing a form."""
    if not descriptors or len(descriptors) > 20:
        raise ValueError("A portal plan needs between 1 and 20 form descriptors")
    raw_steps = mapping.get("steps")
    if not isinstance(raw_steps, list) or len(raw_steps) != len(descriptors):
        raise ValueError("Mapping steps must match the form descriptors one-for-one")
    context = submission_context(store, job_id, version, export_directory, permit_sha256)
    job = context["job"]
    if not isinstance(mapping.get("origin_note", ""), str):
        raise ValueError("origin_note must be text")
    if (
        descriptors[0].url not in {job.apply_url, job.source_url}
        and not mapping.get("origin_note", "").strip()
    ):
        raise ValueError("A different application URL requires an explicit candidate origin_note")
    allowed_urls, allowed_origins = _validated_urls(
        mapping, descriptors, url_validator or validate_url
    )
    steps = []
    values: dict[int, dict[str, str | None]] = {}
    verification_requested = False
    for index, (descriptor, raw_step) in enumerate(zip(descriptors, raw_steps, strict=True)):
        if descriptor.form_count != 1:
            raise ValueError("Each step must contain exactly one form")
        origin(descriptor.url)
        raw_fields = raw_step.get("fields")
        if not isinstance(raw_fields, dict):
            raise ValueError("Each step needs a field mapping")
        expected_keys = {field.key for field in descriptor.fields}
        if len(expected_keys) != len(descriptor.fields) or len(
            {field.selector for field in descriptor.fields}
        ) != len(descriptor.fields):
            raise ValueError("Captured field keys and selectors must be unique")
        if set(raw_fields) != expected_keys:
            missing = sorted(expected_keys - set(raw_fields))
            extra = sorted(set(raw_fields) - expected_keys)
            raise ValueError(f"Unmapped or unknown fields; missing={missing}, extra={extra}")
        action_selector = raw_step.get("action_selector")
        actions = [action for action in descriptor.actions if action.selector == action_selector]
        if len(actions) != 1:
            raise ValueError("The action must be one of the captured form actions")
        action = actions[0]
        if action.destination and action.destination not in allowed_urls:
            raise ValueError(
                "Review the captured action destination and add its exact URL to allowed_urls "
                "in the private mapping. For a new origin, also set allowed_origins and origin_note."
            )
        wait = Wait.model_validate(raw_step.get("wait"))
        final_wait = wait.confirmation is not None or wait.observe_seconds is not None
        if index == len(descriptors) - 1 and not final_wait:
            raise ValueError(
                "The final step requires an employer confirmation rule or visible observation"
            )
        if index < len(descriptors) - 1 and final_wait:
            raise ValueError("Only the final step may use a confirmation or observation wait")
        planned_fields = []
        step_values = {}
        radio_groups = {}
        for field in descriptor.fields:
            source = Source.model_validate(raw_fields[field.key])
            if field.type == "select-multiple":
                raise ValueError("Multi-select fields require manual completion")
            if field.type == "radio":
                if not field.group:
                    raise ValueError("Radio fields require a captured group")
                radio_groups.setdefault(field.group, []).append(field)
            if source.kind == "blank" and field.required:
                raise ValueError("Required fields cannot be left blank")
            if field.type == "file" and source.kind not in {"file", "blank"}:
                raise ValueError("File inputs require an approved export file source")
            if field.type != "file" and source.kind == "file":
                raise ValueError("Export files can only fill file inputs")
            secret_field = field.type == "password" or SECRET_LABEL.search(field.label)
            if source.kind == "secret" and not secret_field:
                raise ValueError("Secrets are limited to password and verification fields")
            if secret_field and source.kind not in {"secret", "blank"}:
                raise ValueError("Passwords and verification codes require hidden runtime input")
            if source.kind == "secret" and field.type != "password":
                if verification_requested:
                    raise ValueError("Only one verification code is supported per application")
                verification_requested = True
            value = resolve_source(store, source, context)
            if field.required and source.kind != "secret" and not (value or "").strip():
                raise ValueError("A required field has no approved value")
            if (
                field.type in {"checkbox", "radio", "select", "select-one"}
                and source.kind != "blank"
            ):
                options = {option.value for option in field.options}
                if field.type == "checkbox":
                    if value not in {"true", "false"}:
                        raise ValueError("Checkbox values must be explicit true or false")
                    if field.required and value != "true":
                        raise ValueError("A required checkbox needs an explicit affirmative answer")
                elif value not in options:
                    raise ValueError(f"Value for {field.label} is not one of the captured options")
            planned_fields.append(PlannedField(**field.model_dump(), source=source))
            step_values[field.key] = value
        for members in radio_groups.values():
            if len({step_values[field.key] for field in members}) != 1:
                raise ValueError("Radio group mappings must have one consistent approved value")
            signatures = {
                tuple((option.value, option.label) for option in field.options) for field in members
            }
            if len(signatures) != 1:
                raise ValueError("Radio group options must be identical")
        steps.append(
            StepPlan(
                url=descriptor.url,
                form_sha256=descriptor_digest(descriptor),
                fields=planned_fields,
                action_selector=action_selector,
                action=action,
                after_upload=(
                    _attached_form(descriptor, raw_step["after_upload"], action, planned_fields)
                    if "after_upload" in raw_step
                    else None
                ),
                wait=wait,
            )
        )
        values[index] = step_values
    plan = PortalPlan(
        permit_sha256=permit_sha256,
        job_id=job_id,
        package_version=version,
        package_sha256=context["package_sha256"],
        export_sha256=context["export_sha256"],
        export_directory=str(context["directory"]),
        allowed_urls=allowed_urls,
        allowed_origins=allowed_origins,
        origin_note=(mapping.get("origin_note") or "").strip() or None,
        steps=steps,
    )
    review_document = build_review(plan, values)
    return {
        "plan": plan,
        "plan_sha256": plan_digest(plan),
        "review": review_document,
        "review_sha256": review_digest(review_document),
        "context": context,
        "values": values,
    }


def validate_plan(
    store: Store,
    plan: PortalPlan,
    expected_plan_sha256: str,
    expected_review_sha256: str,
) -> dict:
    """Revalidate store, package, plan, and redacted review before reservation."""
    if plan_digest(plan) != expected_plan_sha256:
        raise ValueError("Portal plan changed; review the current plan again")
    context = submission_context(
        store, plan.job_id, plan.package_version, plan.export_directory, plan.permit_sha256
    )
    if context["package_sha256"] != plan.package_sha256:
        raise ValueError("Portal plan and approved package differ")
    if context["export_sha256"] != plan.export_sha256:
        raise ValueError("The approved export manifest changed. Review a new plan.")
    values = {}
    for index, step in enumerate(plan.steps):
        step_values = {}
        for field in step.fields:
            step_values[field.key] = resolve_source(store, field.source, context)
        values[index] = step_values
    review_document = build_review(plan, values)
    if review_digest(review_document) != expected_review_sha256:
        raise ValueError("Portal review changed; review the current values again")
    if plan.permit_sha256:
        from careerkit.quiet import verify_plan

        verify_plan(store, plan, context)
    return {
        "context": context,
        "values": values,
        "review": review_document,
        "review_sha256": expected_review_sha256,
    }


def _last_event(db, job_id: str) -> dict | None:
    row = db.execute(
        "SELECT details,at FROM events WHERE job_id=? AND "
        "json_extract(details,'$.workflow')=? ORDER BY id DESC LIMIT 1",
        (job_id, WORKFLOW),
    ).fetchone()
    return {**json.loads(row["details"]), "at": row["at"]} if row else None


def attempt_state(store: Store, job_id: str) -> dict:
    store.job(job_id)
    with store.connect() as db:
        return _last_event(db, job_id) or {"state": "unused"}


def _event_details(plan: PortalPlan, state: str, **extra) -> dict:
    allowed = {
        **({"permit_sha256": plan.permit_sha256} if plan.permit_sha256 else {}),
        "workflow": WORKFLOW,
        "state": state,
        "package_version": plan.package_version,
        "package_sha256": plan.package_sha256,
        "export_sha256": plan.export_sha256,
        "origin": origin(plan.steps[0].url),
        **extra,
    }
    return allowed


def _check_unused(db, job_id: str) -> None:
    # Check the whole history, including attempts made before an older client
    # allowed a second plan to be created after an uncertain submission.
    previous = db.execute(
        "SELECT 1 FROM events WHERE job_id=? AND ("
        "json_extract(details,'$.workflow')='browser-otp-v1' OR "
        "(json_extract(details,'$.workflow')=? AND "
        "json_extract(details,'$.state') <> 'plan_created')) LIMIT 1",
        (job_id, WORKFLOW),
    ).fetchone()
    if previous:
        raise ValueError("This application already has a portal or OTP attempt. Check its status.")


def record_plan(store: Store, plan: PortalPlan, plan_sha256: str, review_sha256: str) -> dict:
    if plan_digest(plan) != plan_sha256:
        raise ValueError("Portal plan hash does not match")
    submission_context(
        store, plan.job_id, plan.package_version, plan.export_directory, plan.permit_sha256
    )
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        _check_unused(db, plan.job_id)
        application = _application(store, plan.job_id)
        details = _event_details(
            plan,
            "plan_created",
            plan_sha256=plan_sha256,
            review_sha256=review_sha256,
        )
        db.execute(
            "INSERT INTO events(job_id,at,status,note,details) VALUES(?,?,?,?,?)",
            (
                plan.job_id,
                now(),
                application["status"],
                "Portal submission plan created",
                json.dumps(details),
            ),
        )
    return {**details, "at": now()}


def reserve_submission(
    store: Store,
    plan: PortalPlan,
    plan_sha256: str,
    review_sha256: str,
    note: str,
) -> dict:
    """Commit the candidate's explicit attempt approval before browser actions."""
    if not note.strip() or len(note) > 2000:
        raise ValueError("A bounded candidate submission-approval note is required")
    validated = validate_plan(store, plan, plan_sha256, review_sha256)
    attempt_id = uuid4().hex
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        previous = _last_event(db, plan.job_id)
        if not previous or previous["state"] != "plan_created":
            raise ValueError("Create and review a current portal plan before submission")
        _check_unused(db, plan.job_id)
        if (
            previous.get("plan_sha256") != plan_sha256
            or previous.get("review_sha256") != review_sha256
        ):
            raise ValueError("The approved plan/review hashes differ from the latest plan")
        application = _application(store, plan.job_id)
        if application["applied_at"] or store.receipts(plan.job_id):
            raise ValueError("This opportunity was already submitted")
        if plan.permit_sha256:
            from careerkit.quiet import check_quota

            check_quota(store, db, plan.permit_sha256)
        details = _event_details(
            plan,
            "submission_reserved",
            attempt_id=attempt_id,
            plan_sha256=plan_sha256,
            review_sha256=review_sha256,
            approval_note=note.strip(),
        )
        db.execute(
            "INSERT INTO events(job_id,at,status,note,details) VALUES(?,?,?,?,?)",
            (
                plan.job_id,
                now(),
                application["status"],
                "Portal submission attempt reserved",
                json.dumps(details),
            ),
        )
    return {
        **details,
        "attempt_id": attempt_id,
        "at": now(),
        "review": validated["review"],
        "values": validated["values"],
        "context": validated["context"],
    }


def verify_reservation(
    store: Store, plan: PortalPlan, attempt_id: str, plan_sha256: str, review_sha256: str
) -> None:
    """Recheck after interactive review, which can last longer than the page load."""
    validate_plan(store, plan, plan_sha256, review_sha256)
    current = attempt_state(store, plan.job_id)
    if (
        current["state"] != "submission_reserved"
        or current.get("attempt_id") != attempt_id
        or current.get("plan_sha256") != plan_sha256
        or current.get("review_sha256") != review_sha256
    ):
        raise ValueError("Portal reservation is no longer current")


def finish_submission(
    store: Store,
    plan: PortalPlan,
    attempt_id: str,
    state: Literal["acknowledgement_observed", "uncertain", "rejected", "cancelled"],
    *,
    confirmation_path: str | None = None,
    confirmation_sha256: str | None = None,
    reason_code: str | None = None,
) -> dict:
    """Close an attempt without logging form values, credentials, cookies, or OTPs."""
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        previous = _last_event(db, plan.job_id)
        if (
            not previous
            or previous["state"] != "submission_reserved"
            or previous.get("attempt_id") != attempt_id
            or previous.get("plan_sha256") != plan_digest(plan)
        ):
            raise ValueError("Use the original reserved portal attempt")
        extra = {}
        if state == "acknowledgement_observed":
            if not confirmation_path or not confirmation_sha256:
                raise ValueError("Acknowledgement needs private excerpt evidence")
            extra = {
                "confirmation_path": confirmation_path,
                "confirmation_sha256": confirmation_sha256,
            }
        elif reason_code:
            if not re.fullmatch(r"[a-z0-9_]{1,80}", reason_code):
                raise ValueError("Reason codes must be bounded lowercase identifiers")
            extra = {"reason_code": reason_code}
        details = _event_details(
            plan,
            state,
            attempt_id=attempt_id,
            plan_sha256=previous["plan_sha256"],
            review_sha256=previous["review_sha256"],
            **extra,
        )
        application = _application(store, plan.job_id)
        db.execute(
            "INSERT INTO events(job_id,at,status,note,details) VALUES(?,?,?,?,?)",
            (
                plan.job_id,
                now(),
                application["status"],
                f"Portal attempt {state}",
                json.dumps(details),
            ),
        )
    return {**details, "at": now()}
