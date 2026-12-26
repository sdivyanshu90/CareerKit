"""Suggest a private, editable mapping for a single captured application form."""

import re
from collections import Counter

from careerkit.portal import FormDescriptor, FormField, origin
from careerkit.profile import contact_keys


def _label(text: str) -> str:
    text = " ".join(text.casefold().split()).strip(" *:")
    return text.removesuffix("(required)").removesuffix("(optional)").strip(" *:")


def _purpose(field: FormField) -> str | None:
    # Input types alone also match references, emergency contacts and account forms.
    label = _label(field.label)
    if field.type == "text" and label in {"name", "full name", "your name", "your full name"}:
        return "name"
    if field.type in {"text", "email"} and label in {
        "email",
        "e-mail",
        "email address",
        "e-mail address",
        "your email",
    }:
        return "email"
    if field.type in {"text", "tel"} and label in {
        "phone",
        "phone number",
        "mobile",
        "mobile number",
        "contact number",
        "telephone",
    }:
        return "phone"
    if field.type == "file" and re.fullmatch(
        r"(?:(?:attach|upload) (?:your )?)?(?:resume|résumé|cv|resume\s*/\s*cv|cv\s*/\s*resume)(?: \(pdf\))?",
        label,
    ):
        return "resume"
    return None


def _sources(context: dict) -> dict:
    profile = context["profile"]
    sources = {}
    if profile.name.strip() and profile.name.strip().casefold() != "candidate":
        sources["name"] = {"kind": "profile", "field": "name"}
    selected = set(context["package"]["selected_fact_ids"])
    contacts = {"email": {}, "phone": {}}
    for fact in profile.effective_approved_facts():
        if fact.category != "contact" or fact.id not in selected:
            continue
        for key in contact_keys(fact.text):
            kind, value = key.split(":", 1)
            contacts[kind][value] = fact.id
    for kind, values in contacts.items():
        if len(values) == 1:
            sources[kind] = {
                "kind": "fact",
                "fact_id": next(iter(values.values())),
                "transform": kind,
            }
    sources["resume"] = {
        "kind": "file",
        "path": str(context["directory"] / "resume.pdf"),
        "sha256": context["manifest"]["artifacts"]["resume.pdf"],
    }
    return sources


def suggest_mapping(
    descriptor: FormDescriptor,
    context: dict,
    *,
    confirmation_selector: str | None,
    confirmation_text: str | None,
) -> tuple[dict, list[str]]:
    """Leave gaps for explicit answers. The caller must still build and review a plan."""
    if descriptor.form_count != 1 or not descriptor.fields:
        raise ValueError("Capture a single application form with visible fields")
    if len({field.key for field in descriptor.fields}) != len(descriptor.fields):
        raise ValueError("Captured fields must have distinct keys")
    if any(field.type == "select-multiple" for field in descriptor.fields):
        raise ValueError("Multi-select fields require manual completion")

    sources = _sources(context)
    purposes = [_purpose(field) for field in descriptor.fields]
    counts = Counter(purposes)
    fields = {}
    missing = []
    for field, purpose in zip(descriptor.fields, purposes, strict=True):
        if not field.required and purpose != "resume":
            fields[field.key] = {"kind": "blank"}
        elif purpose in sources and counts[purpose] == 1:
            fields[field.key] = sources[purpose]
        else:
            fields[field.key] = None
            missing.append(field.key)

    actions = [
        action.selector
        for action in descriptor.actions
        if action.type in {"button", "submit"}
        and _label(action.label) in {"submit", "submit application", "apply", "apply now"}
    ]
    action_selector = actions[0] if len(actions) == 1 else None
    if not action_selector:
        missing.append("action_selector")
    elif any(
        action.selector == action_selector
        and action.destination
        and action.destination != descriptor.url
        for action in descriptor.actions
    ):
        missing.append("allowed_urls")
    confirmation = {
        "selector": (confirmation_selector or "").strip() or None,
        "text_contains": (confirmation_text or "").strip() or None,
    }
    if not all(confirmation.values()):
        missing.append("wait.confirmation")
    mapping = {
        "allowed_urls": [descriptor.url],
        "allowed_origins": [origin(descriptor.url)],
        "steps": [
            {
                "fields": fields,
                "action_selector": action_selector,
                "wait": {"confirmation": confirmation},
            }
        ],
    }
    job = context["job"]
    if descriptor.url not in {job.source_url, job.apply_url}:
        mapping["origin_note"] = ""
        missing.append("origin_note")
    return mapping, missing
