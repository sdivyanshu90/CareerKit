"""Non-interactive campaigns. No batch request itself grants upload authority."""

import json
import logging
import sqlite3
from collections import Counter

import typer

from careerkit import batches, campaign, delegation, portal, portal_browser
from careerkit.applications import digest, draft, export_package, review
from careerkit.matching import evaluate
from careerkit.models import now
from careerkit.portal_mapping import suggest_mapping
from careerkit.security import content_warnings
from careerkit.storage import Store, write_private
from careerkit.tailoring import select_facts


def _permit(store, expected):
    permit = delegation.load(store)
    if permit.digest() != expected:
        raise ValueError("The installed permit differs from the one bound to this run")
    return permit


def check_quota(store, db, expected):
    """Reservations consume the lifetime budget, including interrupted attempts."""
    permit = _permit(store, expected)
    used = db.execute(
        "SELECT count(*) FROM events WHERE CASE WHEN json_valid(details) THEN "
        "json_extract(details,'$.workflow')=? AND "
        "json_extract(details,'$.state')='submission_reserved' AND "
        "json_extract(details,'$.permit_sha256')=? END",
        (portal.WORKFLOW, expected),
    ).fetchone()[0]
    if used >= permit.max_attempts:
        raise ValueError("Standing submission limit reached")


def _blocking_issue(job, package, result):
    if any(
        batches.screening_reason(job, package[key], 1.0)
        for key in ("evaluation", "document_coverage")
    ):
        return "missing_required_evidence"
    if len(content_warnings(job.description)) > 1 or any(
        "embedded instructions" in warning
        or "needs review" in warning
        or "review source" in warning
        or "mass posting" in warning
        for warning in job.warnings
    ):
        return "posting_requires_review"
    if any(
        not finding["evidence"].startswith("letter_emphasis:") for finding in result["findings"]
    ):
        return "package_requires_review"
    return None


def verify_package(store, package, expected):
    """Recompute the exact approved-fact selection. Never impersonate a human reviewer."""
    permit = _permit(store, expected)
    profile = store.profile()
    job = store.job(package["job_id"])
    result = review(package, profile, job)
    if not result["passed"]:
        raise ValueError("Package integrity check failed")
    assessment = package["evaluation"]
    rule = permit.match(profile, job, assessment["score"])
    if _blocking_issue(job, package, result):
        raise ValueError("Incomplete required evidence")
    if package["emphasis_fact_ids"] != select_facts(profile, job):
        raise ValueError("Unexpected fact selection")
    version = package["version"]
    if not any(
        item.get("kind") == "delegated"
        and item.get("permit_sha256") == expected
        and item.get("package_sha256") == digest(package)
        and item.get("passed")
        for item in store.reviews(job.id, version)
    ):
        raise ValueError("No matching delegated decision for this package")
    return rule


def _mapping(form, context, rule):
    mapping, missing = suggest_mapping(
        form,
        context,
        confirmation_selector=rule.confirmation_selector,
        confirmation_text=rule.confirmation_text,
    )
    step = mapping["steps"][0]
    sources = list(step["fields"].values())
    if missing or any(s["kind"] not in {"profile", "fact", "file"} for s in sources):
        raise ValueError("Unrecognized question or optional field")
    if Counter(s.get("transform", s["kind"]) for s in sources) not in (
        Counter(["profile", "email", "file"]),
        Counter(["profile", "email", "phone", "file"]),
    ):
        raise ValueError("Only name, email, optional required phone and PDF are supported")
    if len(form.actions) != 1:
        raise ValueError("Ambiguous action")
    action = form.actions[0]
    if action.method != "post" or action.type != "submit" or action.destination != form.url:
        raise ValueError("Expected one native same-URL POST")
    return mapping


def verify_plan(store, plan, context):
    """Re-derive every form value from the authorized package, never saved answers."""
    if len(plan.steps) != 1:
        raise ValueError("Multiple steps are not permitted")
    rule = verify_package(store, context["package"], plan.permit_sha256)
    step = plan.steps[0]
    job = context["job"]
    if (
        step.url != (job.apply_url or job.source_url)
        or plan.allowed_urls != [step.url]
        or plan.allowed_origins != [portal.origin(step.url)]
        or step.after_upload
        or not step.action
    ):
        raise ValueError("Unexpected form destination or alternate action")
    form = portal.FormDescriptor(
        url=step.url,
        form_count=1,
        fields=[f.model_dump(exclude={"source"}) for f in step.fields],
        actions=[step.action],
    )
    raw = _mapping(form, context, rule)["steps"][0]
    if (
        portal.descriptor_digest(form) != step.form_sha256
        or step.action_selector != raw["action_selector"]
        or step.wait != portal.Wait.model_validate(raw["wait"])
        or any(f.source != portal.Source.model_validate(raw["fields"][f.key]) for f in step.fields)
    ):
        raise ValueError("The delegated plan changed")


def _attempt(store, state, job, package, folder, decision):
    permit_hash = state["quiet"]["permit"]
    permit = _permit(store, permit_hash)
    rule = permit.match(store.profile(), job, package["evaluation"]["score"])
    with store.connect() as db:
        check_quota(store, db, permit_hash)
    url = job.apply_url or job.source_url
    if batches._listing_restriction(job.source, url):
        return "unsupported_url"
    profile_dir = campaign._profile_dir(store, job.id)
    decision["stage"] = "inspecting"
    campaign._save(store, state)
    form = portal_browser.capture(
        store,
        profile_dir,
        url,
        [url],
        [portal.origin(url)],
        delegated=True,
        expected_title=job.title,
    )
    if form.url != url:
        return "form_changed"
    version = package["version"]
    store.save_review(
        job.id,
        version,
        {
            "kind": "delegated",
            "permit_sha256": permit_hash,
            "passed": True,
            "package_sha256": digest(package),
            "at": now(),
        },
    )
    exported = export_package(store, job.id, version=version, permit_sha256=permit_hash)
    directory = exported["directory"]
    context = portal.submission_context(store, job.id, version, directory, permit_hash)
    mapping = _mapping(form, context, rule)
    built = portal.build_plan(
        store, job.id, version, directory, mapping, [form], permit_sha256=permit_hash
    )
    plan = built["plan"]
    ph, rh = built["plan_sha256"], built["review_sha256"]
    verify_plan(store, plan, context)
    campaign._write(folder / "plan.json", plan.model_dump(mode="json"))
    campaign._write(folder / "review.json", built["review"])
    portal.record_plan(store, plan, ph, rh)
    decision.update(
        stage="authorized",
        plan_sha256=ph,
        review_sha256=rh,
        form_sha256=plan.steps[0].form_sha256,
        export_sha256=plan.export_sha256,
    )
    campaign._save(store, state)

    def verify_populated(event):
        # Called only after Chromium verifies the actual controls and attachment.
        if (
            event["step_index"] != 0
            or event["form_sha256"] != decision["form_sha256"]
            or portal.review_digest(event["review"]) != rh
        ):
            return False
        portal.validate_plan(store, plan, ph, rh)
        campaign._write(folder / "populated.json", event)
        return True

    return portal_browser.execute(
        store,
        plan,
        ph,
        rh,
        "Scoped candidate permit " + permit_hash,
        profile_dir,
        before_action=verify_populated,
    )["state"]


def _process_one(store, state, row, decision):
    job = store.job(row["job_id"])
    profile = store.profile()
    if expected := state["quiet"]["permit"]:
        evaluation = evaluate(profile, job)
        try:
            _permit(store, expected).match(profile, job, evaluation["score"])
        except ValueError:
            return "outside_permit"
        if batches.screening_reason(job, evaluation, 1.0):
            return "missing_required_evidence"
    folder = batches.run_folder(store, state["id"]) / "quiet" / job.id
    with store.connect() as db:
        if db.execute("SELECT 1 FROM packages WHERE job_id=?", (job.id,)).fetchone():
            return "existing_package"
    package = store.save_package(job.id, draft(profile, job, select_facts(profile, job)))
    result = review(package, profile, job)
    store.save_review(job.id, package["version"], result)
    decision.update(
        version=package["version"],
        package_sha256=digest(package),
        score=package["evaluation"]["score"],
    )
    if not result["passed"]:
        return "review_failed"
    if not state["quiet"]["permit"]:
        return "prepared_only"
    if issue := _blocking_issue(job, package, result):
        return issue
    return _attempt(store, state, job, package, folder, decision)


def _show_result(store, state, stage):
    quiet = state["quiet"]
    quiet["stage"] = stage
    target = state["config"]["count"]
    announce = stage == "complete" and not quiet.get("announced_at")
    if announce:
        quiet["announced_at"] = now()
    campaign._save(store, state)
    if announce:
        typer.echo(f"{target}/{target} of applications confirmed")


def receipt_recorded(store: Store, job_id: str) -> bool:
    """Reconcile a supplied receipt without starting any new searches or uploads."""
    try:
        with batches.batch_lock(store):
            for path in (store.root / "batches").glob("*/run.json"):
                try:
                    state = batches.load_run(store, path.parent.name)
                except ValueError:
                    continue
                q = state.get("quiet")
                if not q or not any(
                    row["job_id"] == job_id
                    for group in ("review", "handled", "parked")
                    for row in state.get(group, [])
                ):
                    continue
                if campaign._snapshot(store, state)["stage"] == "complete":
                    _show_result(store, state, "complete")
                return True
    except (OSError, ValueError, sqlite3.Error):
        # The receipt is already committed. A concurrent driver or the next
        # continue command will reconcile it without risking a duplicate insert.
        return False
    return False


def drive(store, state):
    logger = logging.getLogger("careerkit.jobs")
    previous = logger.level
    logger.setLevel(logging.ERROR)
    try:
        return _drive(store, state)
    finally:
        logger.setLevel(previous)


def _drive(store, state):
    """Run under the campaign lock. Every role is journaled before any side effect."""
    q = state["quiet"]
    rows = q["jobs"]
    folder = batches.run_folder(store, state["id"])
    # Never replay a partly executed attempt. The tracker independently reserves
    # capacity for any click that might already have reached an employer.
    for row in list(state["review"]):
        jid = row["job_id"]
        if jid in rows and rows[jid]["stage"] in {"started", "inspecting", "authorized"}:
            rows[jid]["stage"] = "interrupted"
            campaign._park(state, jid, "interrupted")
    campaign._save(store, state)
    while True:
        summary = campaign._snapshot(store, state)
        if summary["stage"] in {"complete", "awaiting_evidence", "profile_review"}:
            return _show_result(store, state, summary["stage"])
        if q["permit"]:
            try:
                with store.connect() as db:
                    check_quota(store, db, q["permit"])
            except (ValueError, OSError):
                return _show_result(store, state, "permit_inactive")
        slots = summary["available_slots"]
        prepared = sum(
            rows.get(r["job_id"], {}).get("stage") == "prepared_only" for r in state["review"]
        )
        if not q["permit"] and prepared >= slots:
            return _show_result(store, state, "prepared_only")
        saved = len(state["review"])
        batches.process(state, folder, store, [], slots=min(slots, saved + 25))
        if state["history_issues"]:
            return _show_result(store, state, "history_incomplete")
        pending = [r for r in state["review"] if r["job_id"] not in rows][:25]
        if not pending:
            state["exhausted"] = True
            return _show_result(store, state, "needs_more_sources")
        for row in pending:
            jid = row["job_id"]
            decision = rows[jid] = {"stage": "started", "at": now(), "score": row["score"]}
            campaign._save(store, state)
            try:
                stage = _process_one(store, state, row, decision)
            except portal_browser.PortalBrowserError as exc:
                stage = exc.code
            except (
                ValueError,
                TypeError,
                KeyError,
                OSError,
                sqlite3.IntegrityError,
                OverflowError,
            ):
                stage = "unsupported_or_changed"
            decision["stage"] = stage
            if stage != "prepared_only":
                campaign._park(state, jid, stage)
            campaign._save(store, state)
            if stage == "prepared_only":
                prepared += 1
                if prepared >= slots:
                    return _show_result(store, state, "prepared_only")
            elif "plan_sha256" in decision:
                # A reservation or receipt changes capacity before the next employer.
                if portal.attempt_state(store, jid)["state"] not in {"unused", "plan_created"}:
                    break


def start(store, state, *, prepare_only=False):
    try:
        permit = None if prepare_only else delegation.load(store).digest()
    except (ValueError, OSError):
        permit = None
    state["quiet"] = {"permit": permit, "jobs": {}, "stage": "running"}
    campaign._save(store, state)
    write_private(store.root / "batches" / "latest-quiet.json", json.dumps({"id": state["id"]}))
    drive(store, state)


def latest(store):
    try:
        return batches._read_json(store.root / "batches" / "latest-quiet.json")["id"]
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ValueError("No readable quiet campaign. Supply an explicit run ID") from exc
