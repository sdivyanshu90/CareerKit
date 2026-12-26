"""Reconcile fictional standalone attempts without sending or changing an application."""

import json

import pytest

from careerkit import batches, campaign, portal
from careerkit.cli import app
from careerkit.models import now
from tests import test_campaign
from tests.test_campaign import batch, job, receipt, runner

candidate = test_campaign.store


def attempt(store, role, *states):
    store.save_job(role)
    with store.connect() as db:
        for state in states:
            event = {"workflow": portal.WORKFLOW, "state": state, "attempt_id": role.id}
            db.execute(
                "INSERT INTO events(job_id,at,status,note,details) VALUES(?,?,?,?,?)",
                (role.id, now(), "ready", "Fictional portal event", json.dumps(event)),
            )


def test_include_reconciles_evidence_without_advancing_or_retrying(candidate):
    initial = batch("apply", "--count", "3")
    run_id = initial["run_id"]
    role = job(44)
    attempt(candidate, role, "submission_reserved", "acknowledgement_observed")
    history = candidate.history(role.id)
    result = batch("include", run_id, role.id)
    assert result["current_job_id"] == initial["current_job_id"]
    assert result["stage"] == initial["stage"]
    assert result["portal_attempts"] == 1 and result["confirmed"] == 0
    assert batch("include", run_id, role.id) == result
    assert candidate.history(role.id) == history and not candidate.receipts(role.id)
    receipt(candidate, role.id, "FICT-44")
    assert batch("status", run_id)["confirmed"] == 1
    assert batch("include", run_id, role.id)["remaining"] == 2
    assert len(batches.load_run(candidate, run_id)["handled"]) == 1


def test_include_rejects_foreign_attempts_and_target_overflow(candidate):
    first = batch("apply", "--count", "1")["run_id"]
    second = batch("apply", "--count", "1")["run_id"]
    attempt(candidate, job(31), "submission_reserved")
    assert batch("include", first, "job31")["stage"] == "awaiting_evidence"
    with pytest.raises(ValueError, match="belongs"):
        campaign.include(candidate, second, "job31")
    attempt(candidate, job(32), "submission_reserved")
    with pytest.raises(ValueError, match="remaining"):
        campaign.include(candidate, first, "job32")
    receipt(candidate, "job31", "FICT-31")
    assert batch("include", first, "job31")["stage"] == "complete"
    assert batch("status", second)["confirmed"] == 0


@pytest.mark.parametrize(
    "reason", ["old_job", "old_attempt", "plan_only", "untouched", "old_receipt"]
)
def test_ineligible_attempts_leave_the_checkpoint_unchanged(candidate, reason):
    role = job(7)
    if reason == "old_job":
        candidate.save_job(role)
    if reason == "old_attempt":
        attempt(candidate, role, "submission_reserved")
    run_id = batch("apply", "--count", "3")["run_id"]
    if reason == "untouched":
        candidate.save_job(role)
    elif reason == "plan_only":
        attempt(candidate, role, "plan_created")
    elif reason != "old_attempt":
        attempt(candidate, role, "submission_reserved")
    if reason == "old_receipt":
        receipt(candidate, role.id, "FICT-OLD", observed_at="2024-01-01")
    before = batches.load_run(candidate, run_id)
    result = runner.invoke(app, ["batch", "include", run_id, role.id])
    assert result.exit_code == 1, result.output
    assert batches.load_run(candidate, run_id) == before


def test_reused_receipt_and_role_alias_are_rejected(candidate):
    run_id = batch("apply", "--count", "4")["run_id"]
    attempt(candidate, job(21), "submission_reserved")
    receipt(candidate, "job21", "FICT-123")
    assert batch("include", run_id, "job21")["confirmed"] == 1
    attempt(candidate, job(22), "submission_reserved")
    receipt(candidate, "job22", "FICT-123")
    with pytest.raises(ValueError, match="receipt"):
        campaign.include(candidate, run_id, "job22")
    alias = job(23).model_copy(update={"company": job(21).company})
    attempt(candidate, alias, "submission_reserved")
    with pytest.raises(ValueError, match="belongs"):
        campaign.include(candidate, run_id, alias.id)
    redirected = job(24).model_copy(update={"apply_url": job(21).apply_url})
    attempt(candidate, redirected, "submission_reserved")
    with pytest.raises(ValueError, match="duplicates"):
        campaign.include(candidate, run_id, redirected.id)
    assert batch("status", run_id)["confirmed"] == 1
