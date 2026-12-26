"""Fictional tests for approval-bound portal plans and attempt ledgers."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from careerkit.applications import (
    approve_review,
    digest,
    draft,
    export_package,
    review,
    verify_export,
)
from careerkit.browser import advance_otp
from careerkit.models import Fact, Job, Profile, SubmissionReceipt
from careerkit.portal import (
    FormDescriptor,
    attempt_state,
    build_plan,
    descriptor_digest,
    finish_submission,
    plan_digest,
    record_plan,
    reserve_submission,
    validate_plan,
    verify_reservation,
)
from careerkit.storage import Store, write_private

URL = "https://example.org/jobs/one/apply"


def portal_fixture(tmp_path):
    store = Store(tmp_path / "state")
    profile = store.save_profile(
        Profile(
            name="Fictional Candidate",
            facts=[
                Fact(
                    id="contact",
                    category="contact",
                    text="fictional@example.invalid | +1 (202) 555-0123",
                    approved=True,
                ),
                Fact(
                    id="portfolio",
                    category="link",
                    text="https://example.invalid/portfolio",
                    approved=True,
                ),
                Fact(id="python", category="skill", text="Python", approved=True),
                Fact(id="yes", category="other", text="Yes", approved=True),
            ],
        )
    )
    job, _ = store.save_job(
        Job(
            title="Engineer",
            company="Fictional Team",
            description="Fictional Python engineering role",
            required=["Python"],
            source_url="https://example.org/jobs/one",
            apply_url=URL,
        )
    )
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, package["version"], review(package, profile, job))
    approve_review(
        store,
        job.id,
        "Fictional candidate package approval",
        expected_version=package["version"],
        expected_sha256=digest(package),
    )
    exported = export_package(store, job.id, max_pages=2, version=package["version"])
    export_dir = exported["directory"]
    assert verify_export(export_dir)["verified"]
    manifest = json.loads((Path(export_dir) / "manifest.json").read_text())
    descriptor = FormDescriptor.model_validate(
        {
            "url": URL,
            "form_count": 1,
            "fields": [
                {
                    "key": "email",
                    "label": "Email",
                    "type": "email",
                    "required": True,
                    "selector": "#email",
                },
                {
                    "key": "phone",
                    "label": "Phone",
                    "type": "tel",
                    "required": True,
                    "selector": "#phone",
                },
                {
                    "key": "name",
                    "label": "Full name",
                    "type": "text",
                    "required": True,
                    "selector": "#name",
                },
                {
                    "key": "portfolio",
                    "label": "Portfolio",
                    "type": "url",
                    "required": False,
                    "selector": "#portfolio",
                },
                {
                    "key": "resume",
                    "label": "Resume",
                    "type": "file",
                    "required": True,
                    "selector": "#resume",
                },
                {
                    "key": "authorization",
                    "label": "Work authorization confirmed",
                    "type": "checkbox",
                    "required": True,
                    "selector": "#authorization",
                },
                {
                    "key": "password",
                    "label": "Password",
                    "type": "password",
                    "required": True,
                    "selector": "#password",
                },
            ],
            "actions": [{"selector": "#submit", "label": "Submit application", "type": "submit"}],
        }
    )
    mapping = {
        "allowed_urls": [URL],
        "allowed_origins": ["https://example.org"],
        "steps": [
            {
                "fields": {
                    "email": {"kind": "fact", "fact_id": "contact", "transform": "email"},
                    "phone": {"kind": "fact", "fact_id": "contact", "transform": "phone"},
                    "name": {"kind": "profile", "field": "name"},
                    "portfolio": {"kind": "fact", "fact_id": "portfolio", "transform": "url"},
                    "resume": {
                        "kind": "file",
                        "path": f"{export_dir}/resume.pdf",
                        "sha256": manifest["artifacts"]["resume.pdf"],
                    },
                    "authorization": {
                        "kind": "candidate",
                        "value": "true",
                        "note": "Fictional candidate explicitly confirmed this value",
                        "approved": True,
                    },
                    "password": {"kind": "secret", "prompt": "Fictional hidden password"},
                },
                "action_selector": "#submit",
                "wait": {
                    "confirmation": {
                        "selector": "#confirmation",
                        "text_contains": "Employer received application",
                    }
                },
            }
        ],
    }
    return SimpleNamespace(
        store=store,
        profile=profile,
        job=job,
        package=package,
        export_dir=export_dir,
        manifest=manifest,
        descriptor=descriptor,
        mapping=mapping,
    )


def build(fixture, *, mapping=None, descriptor=None):
    return build_plan(
        fixture.store,
        fixture.job.id,
        fixture.package["version"],
        fixture.export_dir,
        mapping if mapping is not None else fixture.mapping,
        [descriptor if descriptor is not None else fixture.descriptor],
        url_validator=lambda _: None,
    )


def record(fixture, built):
    return record_plan(
        fixture.store,
        built["plan"],
        built["plan_sha256"],
        built["review_sha256"],
    )


def reserve(fixture, built):
    record(fixture, built)
    return reserve_submission(
        fixture.store,
        built["plan"],
        built["plan_sha256"],
        built["review_sha256"],
        "Fictional candidate final submission approval",
    )


def event_text(fixture):
    with fixture.store.connect() as db:
        rows = db.execute(
            "SELECT job_id,details FROM events WHERE job_id=? ORDER BY id", (fixture.job.id,)
        ).fetchall()
    return "\n".join(f"{row['job_id']}\n{row['details'] or ''}" for row in rows)


def application_row(fixture):
    with fixture.store.connect() as db:
        return db.execute(
            "SELECT status,applied_at FROM applications WHERE job_id=?", (fixture.job.id,)
        ).fetchone()


def test_plan_review_binds_package_values_and_redacts_secret(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    assert built["plan"].package_sha256 == digest(fixture.package)
    assert built["plan_sha256"] == plan_digest(built["plan"])
    fields = {field["key"]: field for field in built["review"]["steps"][0]["fields"]}
    assert fields["email"]["value"] == "fictional@example.invalid"
    assert fields["phone"]["value"] == "12025550123"
    assert fields["name"]["value"] == "Fictional Candidate"
    assert fields["portfolio"]["value"] == "https://example.invalid/portfolio"
    assert fields["resume"]["value"] == {
        "file": "resume.pdf",
        "sha256": fixture.manifest["artifacts"]["resume.pdf"],
    }
    assert fields["authorization"]["value"] == "true"
    assert fields["password"]["value"] == "[hidden runtime input]"
    assert built["values"][0]["password"] is None
    assert built["review"]["attestations"][0]["label"] == "Work authorization confirmed"
    serialized = json.dumps(built["review"]) + json.dumps(built["plan"].model_dump(mode="json"))
    assert "s3cr3t" not in serialized
    assert "Fictional hidden password" in serialized


def test_missing_extra_and_unknown_fields_abort(tmp_path):
    fixture = portal_fixture(tmp_path)
    missing = json.loads(json.dumps(fixture.mapping))
    del missing["steps"][0]["fields"]["email"]
    with pytest.raises(ValueError, match="missing=.*email"):
        build(fixture, mapping=missing)
    extra = json.loads(json.dumps(fixture.mapping))
    extra["steps"][0]["fields"]["unknown"] = {"kind": "profile", "field": "name"}
    with pytest.raises(ValueError, match="extra=.*unknown"):
        build(fixture, mapping=extra)
    unknown = json.loads(json.dumps(fixture.mapping))
    unknown["steps"][0]["fields"]["email"]["fact_id"] = "unknown"
    with pytest.raises(ValueError, match="effective approved fact"):
        build(fixture, mapping=unknown)


def test_unapproved_candidate_value_and_invalid_checkbox_abort(tmp_path):
    fixture = portal_fixture(tmp_path)
    unapproved = json.loads(json.dumps(fixture.mapping))
    unapproved["steps"][0]["fields"]["authorization"]["approved"] = False
    with pytest.raises(ValueError, match="explicit approval"):
        build(fixture, mapping=unapproved)
    invalid = json.loads(json.dumps(fixture.mapping))
    invalid["steps"][0]["fields"]["authorization"]["value"] = "yes"
    with pytest.raises(ValueError, match="explicit true or false"):
        build(fixture, mapping=invalid)


def test_secret_and_file_sources_are_limited_to_appropriate_fields(tmp_path):
    fixture = portal_fixture(tmp_path)
    secret = json.loads(json.dumps(fixture.mapping))
    secret["steps"][0]["fields"]["email"] = {"kind": "secret", "prompt": "Hidden"}
    with pytest.raises(ValueError, match="Secrets are limited"):
        build(fixture, mapping=secret)
    wrong_file = json.loads(json.dumps(fixture.mapping))
    wrong_file["steps"][0]["fields"]["email"] = wrong_file["steps"][0]["fields"]["resume"]
    with pytest.raises(ValueError, match="only fill file inputs"):
        build(fixture, mapping=wrong_file)
    missing_file = json.loads(json.dumps(fixture.mapping))
    missing_file["steps"][0]["fields"]["resume"] = {"kind": "profile", "field": "name"}
    with pytest.raises(ValueError, match="File inputs require"):
        build(fixture, mapping=missing_file)


def test_upload_hash_and_export_tampering_abort(tmp_path):
    fixture = portal_fixture(tmp_path)
    wrong_hash = json.loads(json.dumps(fixture.mapping))
    wrong_hash["steps"][0]["fields"]["resume"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Upload hash differs"):
        build(fixture, mapping=wrong_hash)


def test_tampered_export_aborts_before_planning(tmp_path):
    fixture = portal_fixture(tmp_path)
    resume = Path(fixture.export_dir) / "resume.pdf"
    resume.write_bytes(resume.read_bytes() + b"tampered")
    assert not verify_export(fixture.export_dir)["verified"]
    with pytest.raises(ValueError, match="Export verification failed"):
        build(fixture)


def test_reservation_revalidates_the_exact_export_manifest(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    record(fixture, built)
    manifest = Path(fixture.export_dir) / "manifest.json"
    assert built["review"]["export_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    assert verify_export(fixture.export_dir)["verified"]
    with pytest.raises(ValueError, match="export manifest changed"):
        reserve_submission(
            fixture.store,
            built["plan"],
            built["plan_sha256"],
            built["review_sha256"],
            "Fictional attempt approval",
        )


def test_action_and_final_confirmation_are_enforced(tmp_path):
    fixture = portal_fixture(tmp_path)
    action = json.loads(json.dumps(fixture.mapping))
    action["steps"][0]["action_selector"] = "#not-captured"
    with pytest.raises(ValueError, match="captured form actions"):
        build(fixture, mapping=action)
    confirmation = json.loads(json.dumps(fixture.mapping))
    confirmation["steps"][0]["wait"] = {"selector": "#confirmation"}
    with pytest.raises(ValueError, match="final step requires"):
        build(fixture, mapping=confirmation)


def test_cross_origin_requires_explicit_candidate_note(tmp_path):
    fixture = portal_fixture(tmp_path)
    mapping = json.loads(json.dumps(fixture.mapping))
    mapping["allowed_urls"].append("https://other.example/identity")
    mapping["allowed_origins"].append("https://other.example")
    with pytest.raises(ValueError, match="origin_note"):
        build(fixture, mapping=mapping)
    mapping["origin_note"] = "Fictional candidate approved this identity-flow origin"
    built = build(fixture, mapping=mapping)
    assert built["plan"].allowed_origins == ["https://example.org", "https://other.example"]
    assert built["plan"].origin_note == mapping["origin_note"]
    assert built["review"]["origin_note"] == mapping["origin_note"]


def test_post_destination_must_be_reviewed_and_included_in_plan(tmp_path):
    fixture = portal_fixture(tmp_path)
    action = fixture.descriptor.actions[0]
    action.destination = "https://example.org/jobs/one/submit"
    action.method = "post"
    with pytest.raises(ValueError, match="allowed_urls"):
        build(fixture)
    fixture.mapping["allowed_urls"].append(action.destination)
    built = build(fixture)
    assert built["review"]["steps"][0]["action"] == action.model_dump()
    assert built["plan"].steps[0].action.destination == action.destination


@pytest.fixture
def upload_transition(tmp_path):
    case = portal_fixture(tmp_path)
    original = case.descriptor.actions[0]
    original.destination = URL
    original.method = "post"
    after = case.descriptor.model_dump(mode="json")
    after["actions"][0]["selector"] = "#submit-after-upload"
    after["actions"].insert(0, {"selector": "#remove", "label": "Remove file", "type": "button"})
    case.mapping["steps"][0]["after_upload"] = FormDescriptor.model_validate(after).model_dump(
        mode="json"
    )
    return case


def test_review_binds_both_form_hashes_and_the_relocated_submit(upload_transition):
    case = upload_transition
    after = FormDescriptor.model_validate(case.mapping["steps"][0]["after_upload"])
    built = build(case)
    step = built["plan"].steps[0]
    assert step.form_sha256 == descriptor_digest(case.descriptor)
    assert step.action_selector == "#submit"
    assert step.after_upload.form_sha256 == descriptor_digest(after) != step.form_sha256
    assert step.after_upload.action == after.actions[1]
    assert built["review"]["steps"][0]["after_upload"] == {
        "form_sha256": descriptor_digest(after),
        "action": after.actions[1].model_dump(mode="json"),
    }


@pytest.mark.parametrize(
    "change", ["url", "fields", "ambiguous", "label", "method", "type", "destination"]
)
def test_upload_transition_rejects_changed_questions_or_submit(upload_transition, change):
    case = upload_transition
    after = case.mapping["steps"][0]["after_upload"]
    submit = after["actions"][1]
    other = "https://example.org/jobs/other"
    # Allowing navigation to another URL must not permit a different form or action.
    case.mapping["allowed_urls"].append(other)
    if change == "url":
        after["url"] = other
    elif change == "fields":
        after["fields"][0]["label"] = "Manager email"
    elif change == "ambiguous":
        after["actions"].append({**submit, "selector": "#duplicate-submit"})
    else:
        submit[change] = {
            "label": "Submit and join talent pool",
            "method": "get",
            "type": "button",
            "destination": other,
        }[change]
    with pytest.raises(ValueError):
        build(case)


def test_upload_transition_requires_an_actual_approved_file(upload_transition):
    case = upload_transition
    step = case.mapping["steps"][0]
    for field in case.descriptor.fields:
        if field.type == "file":
            field.required = False
    step["after_upload"]["fields"] = case.descriptor.model_dump(mode="json")["fields"]
    step["fields"]["resume"] = {"kind": "blank"}
    with pytest.raises(ValueError):
        build(case)
    del step["after_upload"]
    assert build(case)["values"][0]["resume"] is None


def test_multiple_forms_reach_clear_plan_error(tmp_path):
    fixture = portal_fixture(tmp_path)
    data = fixture.descriptor.model_dump(mode="json")
    data["form_count"] = 2
    descriptor = FormDescriptor.model_validate(data)
    with pytest.raises(ValueError, match="exactly one form"):
        build(fixture, descriptor=descriptor)


def test_wrong_plan_and_review_hashes_abort(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    record(fixture, built)
    with pytest.raises(ValueError, match="Portal plan changed"):
        reserve_submission(
            fixture.store,
            built["plan"],
            "0" * 64,
            built["review_sha256"],
            "Fictional final approval",
        )
    with pytest.raises(ValueError, match="Portal review changed"):
        reserve_submission(
            fixture.store,
            built["plan"],
            built["plan_sha256"],
            "0" * 64,
            "Fictional final approval",
        )
    reserved = reserve_submission(
        fixture.store,
        built["plan"],
        built["plan_sha256"],
        built["review_sha256"],
        "Fictional final approval",
    )
    assert reserved["attempt_id"]


def test_newer_package_and_changed_form_hash_invalidate_plan(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    record(fixture, built)
    changed = fixture.descriptor.model_copy(deep=True)
    changed.fields[0].label = "Changed email label"
    assert descriptor_digest(changed) != built["plan"].steps[0].form_sha256
    fixture.store.save_package(
        fixture.job.id, draft(fixture.store.profile(), fixture.store.job(fixture.job.id))
    )
    with pytest.raises(ValueError, match="newer package"):
        validate_plan(
            fixture.store,
            built["plan"],
            built["plan_sha256"],
            built["review_sha256"],
        )


def test_duplicate_reservation_and_cancel_recovery(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    reserved = reserve(fixture, built)
    assert attempt_state(fixture.store, fixture.job.id)["state"] == "submission_reserved"
    with pytest.raises(ValueError, match="before submission"):
        reserve_submission(
            fixture.store,
            built["plan"],
            built["plan_sha256"],
            built["review_sha256"],
            "Duplicate attempt",
        )
    finished = finish_submission(
        fixture.store,
        built["plan"],
        reserved["attempt_id"],
        "cancelled",
        reason_code="candidate_cancelled",
    )
    assert finished["state"] == "cancelled"
    assert attempt_state(fixture.store, fixture.job.id)["state"] == "cancelled"
    assert application_row(fixture)["applied_at"] is None
    assert fixture.store.receipts(fixture.job.id) == []
    with pytest.raises(ValueError, match="original reserved"):
        finish_submission(fixture.store, built["plan"], reserved["attempt_id"], "cancelled")


def test_existing_receipt_blocks_new_plan(tmp_path):
    fixture = portal_fixture(tmp_path)
    value = "FICTIONAL-EMPLOYER-RECEIPT"
    fixture.store.add_receipt(
        SubmissionReceipt(
            job_id=fixture.job.id,
            package_version=fixture.package["version"],
            channel="portal",
            kind="application_id",
            value=value,
            sha256=hashlib.sha256(value.encode()).hexdigest(),
            note="Fictional employer confirmation",
        )
    )
    with pytest.raises(ValueError, match="already submitted"):
        build(fixture)


@pytest.mark.parametrize("state", ["uncertain", "cancelled", "rejected"])
def test_terminal_attempt_cannot_be_replayed_by_recording_another_plan(tmp_path, state):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    reserved = reserve(fixture, built)
    finish_submission(fixture.store, built["plan"], reserved["attempt_id"], state)
    fixture.store = Store(fixture.store.root)
    with pytest.raises(ValueError, match="already has a portal"):
        record(fixture, build(fixture))
    with pytest.raises(ValueError, match="no longer current"):
        verify_reservation(
            fixture.store,
            built["plan"],
            reserved["attempt_id"],
            built["plan_sha256"],
            built["review_sha256"],
        )
    assert attempt_state(fixture.store, fixture.job.id)["state"] == state


def test_manual_otp_blocks_portal_reservation_even_after_plan(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    record(fixture, built)
    advance_otp(fixture.store, fixture.job.id, "request_reserved")
    with pytest.raises(ValueError, match="OTP attempt"):
        reserve_submission(
            fixture.store,
            built["plan"],
            built["plan_sha256"],
            built["review_sha256"],
            "Fictional attempt",
        )


def test_different_requisition_requires_reviewed_destination(tmp_path):
    fixture = portal_fixture(tmp_path)
    other = "https://example.org/jobs/two/apply"
    fixture.descriptor.url = other
    fixture.mapping["allowed_urls"] = [other]
    with pytest.raises(ValueError, match="different application URL"):
        build(fixture)
    fixture.mapping["origin_note"] = "Candidate reviewed the employer's replacement URL"
    assert build(fixture)["review"]["steps"][0]["url"] == other


def test_one_verification_only_and_never_persist_verification_values(tmp_path):
    fixture = portal_fixture(tmp_path)
    fields = fixture.mapping["steps"][0]["fields"]
    fixture.descriptor.fields[0].label = "Verification code"
    with pytest.raises(ValueError, match="hidden runtime input"):
        build(fixture)
    fields["email"] = {"kind": "secret", "prompt": "Verification code"}
    assert build(fixture)["values"][0]["email"] is None
    fixture.descriptor.fields[1].label = "OTP"
    fields["phone"] = {"kind": "secret", "prompt": "OTP"}
    with pytest.raises(ValueError, match="one verification code"):
        build(fixture)


def test_large_country_select_and_optional_attachments_can_be_blank(tmp_path):
    fixture = portal_fixture(tmp_path)
    data = fixture.descriptor.model_dump(mode="json")
    data["fields"].extend(
        [
            {
                "key": "country",
                "label": "Country",
                "type": "select-one",
                "selector": "#country",
                "options": [{"value": "", "label": ""}]
                + [{"value": str(i), "label": f"Fictional country {i}"} for i in range(250)],
            },
            {"key": "letter", "label": "Letter", "type": "file", "selector": "#letter"},
        ]
    )
    fields = fixture.mapping["steps"][0]["fields"]
    fields["country"] = fields["letter"] = {"kind": "blank"}
    fixture.descriptor = FormDescriptor.model_validate(data)
    built = build(fixture)
    assert built["values"][0]["country"] is None
    assert built["values"][0]["letter"] is None
    assert built["review"]["steps"][0]["form_sha256"] == descriptor_digest(fixture.descriptor)
    fixture.descriptor.fields[-1].required = True
    with pytest.raises(ValueError, match="cannot be left blank"):
        build(fixture)


def test_acknowledgement_does_not_mark_applied_or_add_receipt(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    reserved = reserve(fixture, built)
    path = (
        fixture.store.root
        / "portal-attempts"
        / fixture.job.id
        / reserved["attempt_id"]
        / "confirmation.txt"
    )
    write_private(path, f"{URL}\nEmployer received application FICT-123\n", replace=False)
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    finished = finish_submission(
        fixture.store,
        built["plan"],
        reserved["attempt_id"],
        "acknowledgement_observed",
        confirmation_path=str(path),
        confirmation_sha256=sha256,
    )
    assert finished["state"] == "acknowledgement_observed"
    assert attempt_state(fixture.store, fixture.job.id)["state"] == "acknowledgement_observed"
    row = application_row(fixture)
    assert row["status"] == "ready"
    assert row["applied_at"] is None
    assert fixture.store.receipts(fixture.job.id) == []


def test_event_logs_exclude_form_values_and_sensitive_labels(tmp_path):
    fixture = portal_fixture(tmp_path)
    built = build(fixture)
    reserved = reserve(fixture, built)
    finish_submission(
        fixture.store,
        built["plan"],
        reserved["attempt_id"],
        "uncertain",
        reason_code="fictional_browser_stop",
    )
    events = event_text(fixture)
    for sensitive in (
        "fictional@example.invalid",
        "12025550123",
        "Fictional Candidate",
        "https://example.invalid/portfolio",
        "resume.pdf",
        "Work authorization confirmed",
        "s3cr3t",
    ):
        assert sensitive not in events
    assert fixture.job.id in events
    assert digest(fixture.package) in events
    assert "https://example.org" in events


def test_select_one_validates_options_and_multiple_stops(tmp_path):
    fixture = portal_fixture(tmp_path)
    data = fixture.descriptor.model_dump(mode="json")
    data["fields"].append(
        {
            "key": "level",
            "label": "Level",
            "type": "select-one",
            "required": True,
            "selector": "#level",
            "option_value": None,
            "options": [
                {"value": "junior", "label": "Junior"},
                {"value": "senior", "label": "Senior"},
            ],
        }
    )
    descriptor = FormDescriptor.model_validate(data)
    mapping = json.loads(json.dumps(fixture.mapping))
    mapping["steps"][0]["fields"]["level"] = {
        "kind": "candidate",
        "value": "junior",
        "note": "Fictional candidate selected this option",
        "approved": True,
    }
    built = build(fixture, mapping=mapping, descriptor=descriptor)
    assert built["values"][0]["level"] == "junior"
    mapping["steps"][0]["fields"]["level"]["value"] = "not-captured"
    with pytest.raises(ValueError, match="captured options"):
        build(fixture, mapping=mapping, descriptor=descriptor)
    data["fields"][-1]["type"] = "select-multiple"
    multiple = FormDescriptor.model_validate(data)
    mapping["steps"][0]["fields"]["level"]["value"] = "junior"
    with pytest.raises(ValueError, match="Multi-select"):
        build(fixture, mapping=mapping, descriptor=multiple)


def test_radio_group_requires_one_consistent_value(tmp_path):
    fixture = portal_fixture(tmp_path)
    data = fixture.descriptor.model_dump(mode="json")
    options = [{"value": "yes", "label": "Yes"}, {"value": "no", "label": "No"}]
    for key, value in (("choice_yes", "yes"), ("choice_no", "no")):
        data["fields"].append(
            {
                "key": key,
                "label": f"Choice {value}",
                "type": "radio",
                "required": True,
                "selector": f"#{key}",
                "option_value": value,
                "options": options,
                "group": "choice",
            }
        )
    descriptor = FormDescriptor.model_validate(data)
    mapping = json.loads(json.dumps(fixture.mapping))
    for key in ("choice_yes", "choice_no"):
        mapping["steps"][0]["fields"][key] = {
            "kind": "candidate",
            "value": "yes",
            "note": "Fictional candidate selected one radio group value",
            "approved": True,
        }
    built = build(fixture, mapping=mapping, descriptor=descriptor)
    assert built["values"][0]["choice_yes"] == "yes"
    assert built["values"][0]["choice_no"] == "yes"
    mapping["steps"][0]["fields"]["choice_no"]["value"] = "no"
    with pytest.raises(ValueError, match="consistent"):
        build(fixture, mapping=mapping, descriptor=descriptor)
