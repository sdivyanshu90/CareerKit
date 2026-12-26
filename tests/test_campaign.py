"""Fictional campaign regressions. All provider and browser traffic is intercepted."""

import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from careerkit import batches, campaign, portal, portal_browser
from careerkit.browser import advance_otp
from careerkit.cli import app
from careerkit.models import Fact, Job, Profile, Status
from careerkit.receipts import build_receipt
from careerkit.storage import Store

runner = CliRunner()


def job(n):
    return Job(
        id=f"job{n}",
        title="Backend Engineer",
        company=f"Fictional Employer {n}",
        source="lever",
        source_url=f"https://fictional.invalid/jobs/{n}",
        apply_url=f"https://fictional.invalid/jobs/{n}/apply",
        description="Build Python applications.",
        required=["Python"],
    )


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "candidate"))
    store = Store()
    store.save_profile(
        Profile(
            name="Fictional Candidate",
            facts=[Fact(id="python", category="skill", text="Python", approved=True)],
            preferences={"roles": ["Backend Engineer"]},
        )
    )
    monkeypatch.setattr(batches, "live_search", lambda *_: [job(1), job(2)])
    monkeypatch.setattr(portal, "validate_url", lambda *_: None)
    monkeypatch.setattr(portal_browser, "capture", fake_capture)
    return store


def fake_capture(store, profile, url, urls, origins, **kwargs):
    assert url.endswith("/apply")
    assert urls == [url] and origins == ["https://fictional.invalid"]
    return portal.FormDescriptor(
        url=url,
        form_count=1,
        fields=[
            portal.FormField(
                key="name", type="text", label="Full name", required=True, selector="#name"
            ),
            portal.FormField(
                key="resume", type="file", label="Resume", required=True, selector="#file"
            ),
        ],
        actions=[portal.FormAction(label="Submit", selector="#submit")],
    )


def run(*args):
    result = runner.invoke(app, list(args))
    assert result.exit_code == 0, (result.output, result.exception)
    return result.stdout


def batch(*args):
    return json.loads(run("batch", *args))


def receipt(store, job_id, reference, **kwargs):
    store.add_receipt(
        build_receipt(
            job_id=job_id,
            kind="application_id",
            value=reference,
            channel=kwargs.pop("channel", "ats"),
            **kwargs,
        )
    )


def approved_run():
    first = batch("apply", "--count", "1")
    run_id = first["run_id"]
    assert first["stage"] == "package_review" and first["current_job_id"] == "job1"
    run("applications", "approve", "job1", "--version", "1", "--yes")
    assert batch("next", run_id)["stage"] == "portal_ready"
    return run_id


def plan_run(run_id):
    return batch(
        "portal",
        run_id,
        "job1",
        "--confirmation-selector",
        "#success",
        "--confirmation-text",
        "Fictional confirmation",
    )


def test_unpublished_success_message_can_use_explicit_visible_observation(store):
    run_id = approved_run()
    planned = batch("portal", run_id, "job1", "--observe-seconds", "45")
    assert planned["stage"] == "plan_review"
    wait = planned["review"]["steps"][0]["wait"]
    assert wait["observe_seconds"] == 45 and wait["confirmation"] is None
    result = runner.invoke(
        app,
        [
            "batch",
            "submit",
            run_id,
            "job1",
            "--plan-sha256",
            planned["plan_sha256"],
            "--review-sha256",
            planned["review_sha256"],
            "--note",
            "Fictional approval",
            "--yes",
        ],
    )
    assert result.exit_code != 0 and "--headed" in result.output
    assert portal.attempt_state(store, "job1")["state"] == "plan_created"


def test_unapproved_profile_pauses_before_discovery_and_recovers(store, monkeypatch):
    calls = []

    def search(*args):
        calls.append(args[1])
        return [job(1)]

    monkeypatch.setattr(batches, "live_search", search)
    profile = store.profile()
    profile.facts[0].approved = False
    store.save_profile(profile)
    first = batch("apply", "--count", "100")
    assert first["stage"] == "profile_review" and calls == []
    profile.facts[0].approved = True
    store.save_profile(profile)
    assert batch("next", first["run_id"])["stage"] == "package_review"
    assert calls == ["Backend Engineer"]


def test_new_campaign_is_fresh_review_restarts_and_export_is_idempotent(store):
    first = batch("apply", "--count", "100")
    run_id = first["run_id"]
    assert first["confirmed"] == 0 and first["remaining"] == 100
    assert first["stage"] == "package_review" and first["review"]["passed"]
    assert first["resume"] and first["cover_letter"] and first["claims"]
    assert not (store.root / "applications").exists()
    assert batch("next", run_id)["version"] == 1
    assert len(store.reviews("job1", 1)) == 1
    assert runner.invoke(app, ["batch", "portal", run_id, "job1"]).exit_code != 0
    run("applications", "approve", "job1", "--version", "1", "--yes")
    exported = batch("next", run_id)
    assert Path(exported["export_dir"], "resume.pdf").is_file()
    assert batch("next", run_id)["export_dir"] == exported["export_dir"]
    fresh = batch("apply", "--count", "100")
    assert fresh["run_id"] != run_id and fresh["stage"] == "needs_more_sources"
    assert not store.receipts("job1")


def test_missing_answers_resume_without_recapture_or_inferred_consent(store, monkeypatch):
    run_id = approved_run()

    def capture(*args, **kwargs):
        form = fake_capture(*args, **kwargs)
        form.fields.append(
            portal.FormField(
                key="consent", label="Consent", type="checkbox", required=True, selector="#consent"
            )
        )
        form.actions[0].destination = "https://fictional.invalid/receive"
        return form

    monkeypatch.setattr(portal_browser, "capture", capture)
    missing = batch("portal", run_id, "job1")
    assert set(missing["missing"]) == {"consent", "allowed_urls", "wait.confirmation"}
    assert missing["stage"] == "mapping_required"
    assert batch("next", run_id)["mapping"] == missing["mapping"]
    assert portal.attempt_state(store, "job1")["state"] == "unused"
    mapping = Path(missing["mapping"])
    data = json.loads(mapping.read_text())
    assert data["steps"][0]["fields"]["consent"] is None
    data["allowed_urls"].append("https://fictional.invalid/receive")
    data["steps"][0]["fields"]["consent"] = dict(
        kind="candidate", value="true", approved=True, note="Fictional explicit consent"
    )
    data["steps"][0]["wait"]["confirmation"] = dict(
        selector="#success", text_contains="Application received"
    )
    mapping.write_text(json.dumps(data))
    monkeypatch.setattr(portal_browser, "capture", lambda *_: pytest.fail("recaptured"))
    planned = batch(
        "portal", run_id, "job1", "--descriptor", missing["descriptor"], "--mapping", str(mapping)
    )
    assert planned["stage"] == "plan_review" and planned["review"]["attestations"]
    assert planned["form_sha256"] and planned["review"]["export_sha256"]
    assert batch("status", run_id)["plan_sha256"] == planned["plan_sha256"]


def test_submit_requires_matching_active_job_and_separate_authorization(store, monkeypatch):
    run_id = approved_run()
    planned = plan_run(run_id)
    args = [
        "batch",
        "submit",
        run_id,
        "job1",
        "--plan-sha256",
        planned["plan_sha256"],
        "--review-sha256",
        planned["review_sha256"],
        "--note",
        "Fictional review",
    ]
    monkeypatch.setattr(
        portal_browser, "execute", lambda *_args, **_kwargs: pytest.fail("unauthorized")
    )
    assert runner.invoke(app, args).exit_code != 0
    for index in (3, 5, 7):
        mismatch = [*args, "--yes"]
        mismatch[index] = "job2" if index == 3 else "a" * 64
        assert runner.invoke(app, mismatch).exit_code != 0
    assert portal.attempt_state(store, "job1")["state"] == "plan_created"

    def competing_park(*args, **kwargs):
        state = batches.load_run(store, run_id)
        with batches.batch_lock(store):
            campaign.advance(store, state, ["job1"])
        with kwargs["reservation_guard"]:
            pytest.fail("campaign advanced during preflight")

    monkeypatch.setattr(portal_browser, "execute", competing_park)
    assert runner.invoke(app, [*args, "--yes"]).exit_code != 0
    assert batch("status", run_id)["current_job_id"] == "job2"


@pytest.mark.parametrize(
    "outcome",
    ["uncertain", "rejected", "cancelled", "submission_reserved", "acknowledgement_observed"],
)
def test_spent_attempts_cannot_be_replayed_or_counted(store, outcome):
    run_id = approved_run()
    planned = plan_run(run_id)
    plan = portal.PortalPlan.model_validate_json(Path(planned["plan_path"]).read_text())
    reservation = portal.reserve_submission(
        store, plan, planned["plan_sha256"], planned["review_sha256"], "Fictional decision"
    )
    evidence = store.root / "automatic.txt"
    evidence.write_text("Fictional acknowledgement")
    if outcome != "submission_reserved":
        portal.finish_submission(
            store,
            plan,
            reservation["attempt_id"],
            outcome,
            confirmation_path=str(evidence),
            confirmation_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest(),
        )
    with pytest.raises(ValueError, match="portal attempt"):
        advance_otp(store, "job1", "request_reserved")
    with pytest.raises(ValueError, match="confirmation"):
        store.status("job1", Status.applied)
    progress = batch("next", run_id)
    assert progress["confirmed"] == 0 and progress["remaining"] == 1
    assert progress["outcomes"][outcome] == 1 and progress["portal_attempts"] == 1
    if outcome in {"acknowledgement_observed", "submission_reserved"}:
        assert progress["current_job_id"] is None and progress["stage"] == "awaiting_evidence"
    else:
        assert progress["current_job_id"] == "job2"
    if outcome == "acknowledgement_observed":
        with pytest.raises(ValueError, match="separate employer confirmation"):
            store.add_receipt(
                build_receipt(
                    job_id="job1",
                    channel="portal",
                    kind="portal_transcript",
                    file_path=evidence,
                    value="Fictional acknowledgement",
                )
            )
        receipt(store, "job1", "FICT-123")
        assert batch("next", run_id)["stage"] == "complete"


def test_unsupported_form_parks_and_refills_even_after_restart(store, monkeypatch):
    run_id = approved_run()

    def blocked(*args, **kwargs):
        raise portal_browser.PortalBrowserError("captcha", "Fictional challenge")

    monkeypatch.setattr(portal_browser, "capture", blocked)
    assert runner.invoke(app, ["batch", "portal", run_id, "job1"]).exit_code != 0
    assert batch("status", run_id)["stage"] == "ready_to_advance"
    replacement = batch("next", run_id)
    assert replacement["current_job_id"] == "job2" and replacement["blocked_reasons"] == {
        "captcha": 1
    }
    assert replacement["portal_attempts"] == 0


def test_new_search_replenishes_only_one_campaign_and_keeps_target(store, monkeypatch):
    monkeypatch.setattr(batches, "live_search", lambda *args: [])
    initial = batch("apply", "--count", "2")
    second = batch("apply", "--count", "2")
    assert initial["stage"] == "needs_more_sources"
    monkeypatch.setattr(batches, "live_search", lambda *args: [job(3), job(4)])
    run_id = initial["run_id"]
    other = run("batch", "search", "--query", "Software").splitlines()[0].split()[1]
    receipt(store, "job3", "FICT-ALREADY-SENT")
    pooled = batch("next", run_id, "--add-run", other)
    assert pooled["current_job_id"] == "job4" and pooled["remaining"] == 2
    assert batch("next", run_id, "--add-run", other)["linked_runs"] == [other]
    for args in (["next", second["run_id"], "--add-run", other], ["next", other]):
        assert "already belongs" in runner.invoke(app, ["batch", *args]).output
    assert batch("next", run_id, "--park", "job4")["stage"] == "needs_more_sources"


def test_old_receipts_repeated_evidence_and_self_reports_never_reach_target(store, monkeypatch):
    monkeypatch.setattr(batches, "live_search", lambda *_: [job(i) for i in range(6)])
    run_id = batch("apply", "--count", "5")["run_id"]
    receipt(store, "job0", "FICT-1")
    receipt(store, "job0", "FICT-2")
    receipt(store, "job1", "FICT-1")
    receipt(store, "job2", "FICT-3", channel="email")
    receipt(store, "job3", "FICT-4", observed_at="2020-01-01")
    store.status("job4", Status.applied)
    result = batch("next", run_id)
    assert result["confirmed"] == 1 and result["remaining"] == 4
    assert result["current_job_id"] == "job5"
    assert result["outcomes"]["closed_or_unconfirmed"] == 4


def test_corrected_profile_requires_current_review_and_rescreens_reserves(store):
    run_id = approved_run()
    profile = store.profile()
    profile.facts.append(Fact(id="db", category="skill", text="SQL", approved=True))
    store.save_profile(profile)
    assert batch("next", run_id)["stage"] == "revision_required"
    run("applications", "draft", "job1")
    assert batch("next", run_id)["stage"] == "package_review"
    profile.facts[0].approved = False
    store.save_profile(profile)
    assert batch("next", run_id)["stage"] == "needs_more_sources"


def test_100_role_goal_counts_unique_candidate_receipts_across_restarts(store, monkeypatch):
    # Exercise the full queue size and replacement path without contacting employers.
    pool = [job(i) for i in range(102)]
    monkeypatch.setattr(batches, "live_search", lambda *_: [*pool, pool[0]])
    result = batch("apply", "--count", "100")
    run_id = result["run_id"]
    assert result["current_job_id"] == "job0"
    result = batch("next", run_id, "--park", "job0")
    store.status("job1", Status.withdrawn)
    seen = set()
    for i in range(100):
        store = Store()
        state = batches.load_run(store, run_id)
        with batches.batch_lock(store):
            result = campaign.advance(store, state, [])
        job_id = result["current_job_id"]
        assert result["stage"] == "package_review"
        assert result["confirmed"] == i and job_id not in seen
        seen.add(job_id)
        receipt(store, job_id, f"FICT-{i}")
    final = batch("next", run_id)
    assert final["stage"] == "complete" and final["confirmed"] == 100 and final["remaining"] == 0
    assert final["portal_attempts"] == 0 and len(seen) == 100
