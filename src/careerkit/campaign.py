"""Advance a private shortlist to one reviewed application at a time."""

from __future__ import annotations

import json
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from careerkit import batches, portal, portal_browser
from careerkit.applications import draft, export_package, review
from careerkit.matching import evaluate
from careerkit.models import Job
from careerkit.portal_cli import _confirm_populated_action
from careerkit.portal_mapping import suggest_mapping
from careerkit.storage import Store, write_private

# Keep the first review close to the search and bound repeated eligibility checks.
WINDOW = 5


def _save(store: Store, state: dict) -> None:
    batches.checkpoint(batches.run_folder(store, state["id"]), state)


def _check_owner(store: Store, run_id: str) -> None:
    # Ownership lives only in the parent. One atomic file update links the
    # selections without a two-file commit window on interruption.
    for path in (store.root / "batches").glob("*/run.json"):
        if path.parent.name == run_id:
            continue
        try:
            previous = batches._read_json(path)
        except (OSError, ValueError):
            continue  # The normal history scan will flag this before any attempt.
        if (
            isinstance(previous, dict)
            and isinstance(previous.get("linked_runs"), list)
            and run_id in previous["linked_runs"]
        ):
            raise ValueError(f"This search already belongs to campaign {path.parent.name}")


def _join(store: Store, state: dict, other_id: str) -> None:
    """Copy a fresh search's selections into the parent in a single checkpoint."""
    if other_id in state.get("linked_runs", []):
        return
    other = batches.load_run(store, other_id)
    _check_owner(store, other_id)
    if (
        other_id == state["id"]
        or other.get("campaign")
        or other.get("created", "") < state["created"]
    ):
        raise ValueError("Add a new batch search started after this campaign")
    if state["profile_sha256"] != other["profile_sha256"] or other.get("history_issues"):
        raise ValueError("Additional search needs the same profile and readable history")
    seen = set()
    with store.connect() as db:
        busy, _, _ = batches._tracker_history(db, None)
    seen.update(busy)
    for row in state["review"] + state["parked"] + state.get("handled", []):
        seen.update(batches.identities(row))
    for row in other["review"]:
        if not seen.intersection(batches.identities(row, lookup=True)):
            state["review"].append(row)
            seen.update(batches.identities(row))
    state.setdefault("linked_runs", []).append(other_id)


def _snapshot(store: Store, state: dict) -> dict:
    """Reconcile the run against durable events and candidate evidence after every restart."""
    if not state.get("created"):
        raise ValueError("This legacy search lacks a start time. Start a new application campaign")
    start = datetime.fromisoformat(state["created"])
    selected = {
        item["job_id"]: item
        for item in state["review"] + state["parked"] + state.get("handled", [])
    }
    parked = {row["job_id"] for row in state["parked"]}
    events = {}
    confirmed = set()
    used_evidence = set()
    with store.connect() as db:
        db.execute("BEGIN")
        # A shared confirmation screenshot or ID cannot grant credit twice, even across runs.
        for receipt in db.execute(
            "SELECT job_id,sha256,created,observed_at FROM submission_receipts "
            "WHERE channel IN ('portal','ats') ORDER BY id"
        ):
            key = receipt["sha256"]
            if key in used_evidence:
                continue
            used_evidence.add(key)
            job_id = receipt["job_id"]
            if job_id not in selected:
                continue
            observed = datetime.fromisoformat(receipt["observed_at"])
            if (
                observed.tzinfo
                and observed >= start
                and datetime.fromisoformat(receipt["created"]) >= start
            ):
                confirmed.add(job_id)
        for row in db.execute(
            "SELECT job_id,details FROM events WHERE CASE WHEN json_valid(details) THEN "
            "json_extract(details,'$.workflow') IN (?, 'browser-otp-v1') END ORDER BY id",
            (portal.WORKFLOW,),
        ):
            if row["job_id"] in selected:
                event = json.loads(row["details"])
                if event["state"] != "plan_created":
                    events[row["job_id"]] = event
        inactive = {
            row[0]
            for row in db.execute(
                "SELECT job_id FROM applications WHERE applied_at IS NOT NULL OR "
                "status NOT IN ('discovered','shortlisted','drafting','ready') "
                "UNION SELECT job_id FROM submission_receipts"
            )
        }
    counts = Counter()
    pending = []
    reasons = Counter()
    backlog = []
    for job_id, item in selected.items():
        event = events.get(job_id, {})
        outcome = event.get("state")
        if job_id in confirmed:
            continue
        if outcome and outcome != "plan_created":
            if event.get("workflow") != portal.WORKFLOW:
                outcome = "verification"
            counts[outcome] += 1
            if outcome in {"acknowledgement_observed", "uncertain", "submission_reserved"}:
                pending.append({"job_id": job_id, "state": outcome})
            if event.get("reason_code"):
                reasons[event["reason_code"]] += 1
        elif job_id in inactive:
            counts["closed_or_unconfirmed"] += 1
        elif job_id in parked:
            counts["parked"] += 1
            reasons[item.get("reason") or "parked_by_candidate"] += 1
        else:
            backlog.append(job_id)
    target = state["config"]["count"]
    remaining = max(0, target - len(confirmed))
    capacity = max(
        0,
        remaining
        - counts["acknowledgement_observed"]
        - counts["submission_reserved"]
        - (counts["uncertain"] if state.get("quiet") else 0),
    )
    if remaining == 0:
        stage = "complete"
    elif not capacity:
        stage = "awaiting_evidence"
    elif not store.profile().effective_approved_facts():
        stage = "profile_review"
    elif not backlog and state.get("exhausted"):
        stage = "needs_more_sources"
    else:
        stage = "ready_to_advance"
    exclusions = Counter()
    for source in state["sources"].values():
        exclusions.update(source.get("exclusions", {}))
    return {
        "run_id": state["id"],
        "target": target,
        "confirmed": len(confirmed),
        "portal_attempts": sum(
            event.get("workflow") == portal.WORKFLOW for event in events.values()
        ),
        "remaining": remaining,
        "stage": stage,
        "current_job_id": backlog[0] if stage == "ready_to_advance" and backlog else None,
        "queued": len(backlog),
        "available_slots": capacity,
        "pending": pending,
        "outcomes": dict(counts),
        "blocked_reasons": dict(reasons),
        "skipped": len(state["skipped"]),
        "history_issues": state.get("history_issues", []),
        "sources_blocked": sum(s["state"] != "searched" for s in state["sources"].values()),
        "source_failures": [
            source["reason"]
            for source in state["sources"].values()
            if source["state"] != "searched"
        ][:5],
        "screened_out": sum(exclusions.values()),
        "screening_reasons": dict(exclusions.most_common(5)),
        "linked_runs": state.get("linked_runs", []),
    }


def status(store: Store, run_id: str) -> dict:
    state = batches.load_run(store, run_id)
    if not state.get("campaign"):
        _check_owner(store, run_id)
    result = _snapshot(store, state)
    if result["current_job_id"] == state.get("current", {}).get("job_id"):
        result.update(state.get("current", {}))
    if quiet := state.get("quiet"):
        result["quiet_stage"] = "complete" if not result["remaining"] else quiet["stage"]
        result["permit_bound"] = bool(quiet["permit"])
        result["quiet_outcomes"] = dict(Counter(item["stage"] for item in quiet["jobs"].values()))
        result["prepared_ids"] = [
            row["job_id"]
            for row in state["review"]
            if quiet["jobs"].get(row["job_id"], {}).get("stage") == "prepared_only"
        ]
        result["stage"] = result["quiet_stage"]
        result["current_job_id"] = None
    return result


def _fresh_attempt(db, job_id: str, started: datetime) -> None:
    """Only a fresh reservation can associate an outside job with this target."""
    reservation = None
    for row in db.execute(
        "SELECT at, details, status FROM events WHERE job_id=? ORDER BY id", (job_id,)
    ):
        at = datetime.fromisoformat(row["at"])
        if not at.tzinfo or at <= started:
            raise ValueError("This job predates the campaign")
        event = json.loads(row["details"])
        if not isinstance(event, dict):
            raise ValueError("Unreadable application history")
        if event.get("workflow") == "browser-otp-v1":
            raise ValueError("This job has a separate verification attempt")
        if reservation is None and (event.get("receipt_id") or row["status"] == "applied"):
            raise ValueError("This job was submitted before the portal attempt")
        if event.get("workflow") != portal.WORKFLOW or event.get("state") == "plan_created":
            continue
        if event.get("state") == "submission_reserved" and reservation is None:
            if not event.get("attempt_id"):
                raise ValueError("Missing portal attempt ID")
            reservation = at, event["attempt_id"]
        elif (
            not reservation
            or event.get("attempt_id") != reservation[1]
            or event.get("state") == "submission_reserved"
        ):
            raise ValueError("Conflicting portal attempt history")
    if not reservation:
        raise ValueError("This job needs a recorded portal reservation after the campaign began")
    for row in db.execute(
        "SELECT created,observed_at,EXISTS(SELECT 1 FROM submission_receipts other "
        "WHERE other.sha256=r.sha256 AND other.job_id!=r.job_id) AS reused "
        "FROM submission_receipts r WHERE job_id=?",
        (job_id,),
    ):
        if row["reused"]:
            raise ValueError("This receipt is already associated with another job")
        for field in ("observed_at", "created"):
            at = datetime.fromisoformat(row[field])
            if not at.tzinfo or at < reservation[0]:
                raise ValueError("This receipt predates the portal attempt")


def include(store: Store, run_id: str, job_id: str) -> dict:
    """Reconcile one existing standalone attempt without touching the application or queue."""
    with batches.batch_lock(store), store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        state = batches.load_run(store, run_id)
        if not state.get("campaign") or not state.get("created"):
            raise ValueError("Choose an existing application campaign")
        job = store.job(job_id)
        _fresh_attempt(db, job_id, datetime.fromisoformat(state["created"]))
        if any(
            row["job_id"] == job_id
            for group in ("review", "parked", "handled")
            for row in state.get(group, [])
        ):
            return status(store, run_id)
        if not _snapshot(store, state)["available_slots"]:
            raise ValueError("This campaign has no remaining application slots")
        url = job.source_url or job.apply_url
        if reason := batches._listing_restriction(job.source, url):
            raise ValueError(reason)
        keys = batches.identities(job.model_dump(), lookup=True)
        if job.apply_url:
            keys.update(batches.identities({"source_url": job.apply_url}))
        issues = []
        prior = batches.prior_roles(store.root / "batches", state, issues)
        if issues:
            raise ValueError("Resolve the duplicate-history warnings before including an attempt")
        if keys & prior:
            raise ValueError("This posting already belongs to a run")
        for row in db.execute("SELECT data FROM jobs WHERE id!=?", (job_id,)):
            other = json.loads(row["data"])
            if not isinstance(other, dict):
                raise ValueError("Unreadable job history prevents duplicate checking")
            aliases = batches.identities(other)
            if other.get("apply_url"):
                aliases.update(batches.identities({"source_url": other["apply_url"]}))
            if keys & aliases:
                raise ValueError("This posting duplicates an existing job")
        state.setdefault("handled", []).append(
            {
                "job_id": job_id,
                "company": job.company,
                "title": job.title,
                "source_url": url,
                "score": evaluate(store.profile(), job)["score"],
                "reason": "standalone_portal_attempt",
            }
        )
        _save(store, state)
        return status(store, run_id)


def _current(store: Store, run_id: str, job_id: str, stages: set[str]) -> tuple[dict, dict]:
    state = batches.load_run(store, run_id)
    current = state.get("current", {})
    snapshot = _snapshot(store, state)
    if (
        snapshot["current_job_id"] != job_id
        or current.get("job_id") != job_id
        or current.get("stage") not in stages
    ):
        raise ValueError(
            "This job is not at that campaign step. Run batch next for current progress"
        )
    if state.get("history_issues"):
        raise ValueError("Resolve the duplicate-history warnings before a portal attempt")
    return state, current


def _park(state: dict, job_id: str, reason: str) -> None:
    item = next(row for row in state["review"] if row["job_id"] == job_id)
    state["review"].remove(item)
    state["parked"].append({**item, "reason": reason})
    if state.get("current", {}).get("job_id") == job_id:
        state.pop("current")


def _prepare(store: Store, state: dict, job: Job) -> dict:
    """Keep the candidate's own revisions and resume an existing review or export."""
    job_id = job.id
    profile = store.profile()
    with store.connect() as db:
        exists = db.execute("SELECT 1 FROM packages WHERE job_id=?", (job_id,)).fetchone()
    package = store.package(job_id) if exists else store.save_package(job_id, draft(profile, job))
    version = package["version"]
    checks = review(package, profile, job)
    package_hash = checks["package_sha256"]
    reviews = store.reviews(job_id, version)
    if not any(
        r["kind"] == "deterministic"
        and r["package_sha256"] == package_hash
        and r["passed"] == checks["passed"]
        for r in reviews
    ):
        store.save_review(job_id, version, checks)
    current = {
        "job_id": job_id,
        "company": job.company,
        "title": job.title,
        "version": version,
        "package_sha256": package_hash,
        "application_url": job.apply_url or job.source_url,
    }
    previous = state.get("current", {})
    if not checks["passed"] or not any(
        r["kind"] == "human" and r["passed"] and r["package_sha256"] == package_hash
        for r in reviews
    ):
        current["stage"] = "package_review" if checks["passed"] else "revision_required"
        state["current"] = current
        return {
            **current,
            "resume": package["resume"],
            "cover_letter": package["cover_letter"],
            "claims": package["claims"],
            "gaps": package["evaluation"]["gaps"],
            "review": checks,
        }
    if (
        previous.get("job_id") == job_id
        and previous.get("version") == version
        and previous.get("package_sha256") == package_hash
        and previous.get("export_dir")
    ):
        portal.submission_context(store, job_id, version, previous["export_dir"])
        return previous
    exported = export_package(store, job_id, version=version)
    current.update(
        stage="portal_ready", export_dir=exported["directory"], validation=exported["validation"]
    )
    state["current"] = current
    return current


def advance(store: Store, state: dict, park: list[str], add_run: str | None = None) -> dict:
    """Called under the batch mutex. Only local preparation can advance automatically."""
    if "quiet" in state:
        raise ValueError("Use batch continue to resume a quiet campaign")
    folder = batches.run_folder(store, state["id"])
    if not state.get("campaign"):
        _check_owner(store, state["id"])
    state["profile_sha256"] = batches._search_profile_digest(store.profile())
    if add_run:
        _join(store, state, add_run)
    state["campaign"] = True
    state["exhausted"] = False
    while True:
        summary = _snapshot(store, state)
        slots = min(WINDOW, summary["available_slots"])
        if not slots or summary["stage"] == "profile_review":
            _save(store, state)
            return summary
        batches.process(state, folder, store, park, slots=slots)
        park = []
        summary = _snapshot(store, state)
        job_id = summary["current_job_id"]
        if not job_id:
            state["exhausted"] = True
            _save(store, state)
            return _snapshot(store, state)
        job = store.job(job_id)
        restriction = batches._listing_restriction(job.source, job.apply_url or job.source_url)
        if restriction:
            _park(state, job_id, restriction)
            _save(store, state)
            continue
        try:
            result = _prepare(store, state, job)
        except (ValueError, OSError) as exc:
            raise ValueError(
                f"Preparation stopped for {job_id}: {exc}. Correct the package or use "
                f"batch next {state['id']} --park {job_id}"
            ) from exc
        _save(store, state)
        return {**summary, **result}


def _profile_dir(store: Store, job_id: str) -> str:
    return str(store.root / "browser-profiles" / f"application-{job_id}")


def _write(path: Path, value: dict) -> None:
    write_private(path, json.dumps(value, indent=2, ensure_ascii=False), replace=False)


def prepare_portal(
    store: Store,
    run_id: str,
    job_id: str,
    *,
    descriptor: Path | None,
    mapping: Path | None,
    confirmation_selector: str | None,
    confirmation_text: str | None,
    observe_seconds: int | None,
    headed: bool,
) -> dict:
    state, current = _current(
        store, run_id, job_id, {"portal_ready", "mapping_required", "plan_review"}
    )
    version, directory = current["version"], current["export_dir"]
    context = portal.submission_context(store, job_id, version, directory)
    if (descriptor is None) != (mapping is None):
        raise ValueError("Provide both --descriptor and --mapping to finish a saved capture")
    if observe_seconds and (confirmation_selector or confirmation_text):
        raise ValueError("Choose a known confirmation rule or visible observation")
    folder = batches.run_folder(store, run_id) / "portal" / job_id / uuid4().hex
    if descriptor is None:
        job = context["job"]
        url = job.apply_url or job.source_url
        if reason := batches._listing_restriction(job.source, url):
            raise ValueError(reason)
        try:
            form = portal_browser.capture(
                store, _profile_dir(store, job_id), url, [url], [portal.origin(url)], headed=headed
            )
        except portal_browser.PortalBrowserError as exc:
            _park(state, job_id, exc.code)
            _save(store, state)
            raise ValueError(
                f"Role parked ({exc.code}). Continue with batch next {run_id}"
            ) from None
        if (
            form.form_count != 1
            or not any(f.type == "file" for f in form.fields)
            or any(f.type == "select-multiple" for f in form.fields)
        ):
            _park(state, job_id, "unsupported_form_or_no_pdf_upload")
            _save(store, state)
            raise ValueError(f"Unsupported form parked. Continue with batch next {run_id}")
        data, missing = suggest_mapping(
            form,
            context,
            confirmation_selector=confirmation_selector,
            confirmation_text=confirmation_text,
        )
        if observe_seconds:
            data["steps"][0]["wait"] = {"observe_seconds": observe_seconds}
            missing.remove("wait.confirmation")
        descriptor = folder / "descriptor.json"
        mapping = folder / "mapping.json"
        _write(descriptor, form.model_dump(mode="json"))
        _write(mapping, data)
        for key in ("plan_path", "review_path", "plan_sha256", "review_sha256", "form_sha256"):
            current.pop(key, None)
        current.update(
            stage="mapping_required",
            descriptor=str(descriptor),
            mapping=str(mapping),
            missing=missing,
        )
        _save(store, state)
        if missing:
            return {**_snapshot(store, state), **current}
    else:
        if confirmation_selector or confirmation_text or observe_seconds:
            raise ValueError("Supply the confirmation rule in the saved mapping")
        if str(descriptor.absolute()) != current.get("descriptor"):
            raise ValueError("Use the current job's captured descriptor")
        form = portal.FormDescriptor.model_validate(batches._read_json(descriptor))
        data = batches._read_json(mapping)
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("steps"), list)
            or len(data["steps"]) != 1
            or not isinstance(data["steps"][0], dict)
        ):
            raise ValueError("Use one step in the saved form mapping")
    if form.url != current["application_url"]:
        raise ValueError("The capture must match the reviewed application URL")
    built = portal.build_plan(store, job_id, version, directory, data, [form])
    plan = built["plan"]
    if not any(
        field.source.kind == "file" and field.source.path == str(Path(directory) / "resume.pdf")
        for field in plan.steps[0].fields
    ):
        raise ValueError("Map the verified resume.pdf upload before planning the application")
    plan_path = folder / "plan.json"
    review_path = folder / "review.json"
    _write(plan_path, plan.model_dump(mode="json"))
    _write(review_path, built["review"])
    portal.record_plan(store, plan, built["plan_sha256"], built["review_sha256"])
    current.update(
        stage="plan_review",
        plan_path=str(plan_path),
        review_path=str(review_path),
        plan_sha256=built["plan_sha256"],
        review_sha256=built["review_sha256"],
        form_sha256=plan.steps[0].form_sha256,
        mapping=str(mapping),
        missing=[],
    )
    _save(store, state)
    return {**_snapshot(store, state), **current, "review": built["review"]}


def submit(
    store: Store,
    run_id: str,
    job_id: str,
    *,
    plan_sha256: str,
    review_sha256: str,
    note: str,
    yes: bool,
    headed: bool,
) -> dict:
    if not yes:
        raise ValueError("Authorize this one reviewed portal plan with --yes before continuing")

    def reviewed_step():
        _, step = _current(store, run_id, job_id, {"plan_review"})
        if (plan_sha256, review_sha256) != (step["plan_sha256"], step["review_sha256"]):
            raise ValueError("Plan or review hash differs from this job's current campaign review")
        return step

    @contextmanager
    def reservation_guard():
        with batches.batch_lock(store):
            reviewed_step()
            yield

    current = reviewed_step()
    plan = portal.PortalPlan.model_validate(batches._read_json(Path(current["plan_path"])))
    if plan.job_id != job_id or plan.package_version != current["version"]:
        raise ValueError("Campaign plan is for another job or package")
    # The portal's transactional reservation guards concurrent calls and survives interruptions.
    result = portal_browser.execute(
        store,
        plan,
        plan_sha256,
        review_sha256,
        note,
        _profile_dir(store, job_id),
        reservation_guard=reservation_guard(),
        before_action=lambda event: _confirm_populated_action(plan, event),
        headed=headed,
    )
    return {"attempt": result, "campaign": status(store, run_id)}
