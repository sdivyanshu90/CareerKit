"""Quiet campaign preparation, recovery and scope binding with fictional data."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from typer.testing import CliRunner

from careerkit import batches, portal_browser, quiet
from careerkit.cli import app
from careerkit.models import Fact, Job, Profile, Status
from careerkit.storage import Store


def opening(index):
    return Job(
        id=f"fictional{index}",
        title="Backend Engineer",
        company=f"Fictional Employer {index}",
        location="Fictional City",
        source="greenhouse:fictional",
        source_url=f"https://example.org/jobs/{index}",
        apply_url=f"https://example.org/jobs/{index}/apply",
        description="Build Python services.",
        required=["Python"],
    )


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "private"))
    store = Store()
    store.save_profile(
        Profile(
            name="Fictional Candidate",
            preferences={"roles": ["Backend Engineer"]},
            facts=[
                Fact(category="contact", text="applicant@example.invalid", approved=True),
                Fact(category="experience", text="Built Python services.", approved=True),
                Fact(category="skill", text="Python", approved=True),
            ],
        )
    )
    monkeypatch.setattr(batches, "live_search", lambda *_: [opening(i) for i in range(1, 6)])

    def forbidden(*args, **kwargs):
        pytest.fail("A prepare-only run reached the browser or exported a package")

    monkeypatch.setattr(portal_browser, "capture", forbidden)
    monkeypatch.setattr(portal_browser, "execute", forbidden)
    monkeypatch.setattr(quiet, "export_package", forbidden)
    return store


def batch(*args):
    result = CliRunner().invoke(app, ["batch", *args], input="")
    assert result.exit_code == 0, (result.output, result.exception)
    return result.stdout.strip()


def assert_prepared(store, expected):
    with store.connect() as db:
        versions = db.execute("SELECT job_id, version FROM packages ORDER BY job_id").fetchall()
    assert [tuple(row) for row in versions] == [(job_id, 1) for job_id in sorted(expected)]
    for job_id in expected:
        (check,) = store.reviews(job_id, 1)
        assert check["kind"] == "deterministic" and check["passed"]
        assert not store.receipts(job_id)
    assert not store.applications(Status.applied)
    assert not (store.root / "applications").exists()


def test_quiet_prepares_target_silently_and_restarts_without_repeating(store, monkeypatch):
    assert batch("apply", "--quiet", "--count", "3") == ""
    expected = ["fictional1", "fictional2", "fictional3"]
    assert_prepared(store, expected)
    summary = json.loads(batch("status"))
    assert summary["target"] == summary["remaining"] == 3
    assert summary["confirmed"] == summary["portal_attempts"] == 0
    run_id = summary["run_id"]
    monkeypatch.setattr(batches, "live_search", lambda *_: pytest.fail("Repeated search"))
    assert batch("continue", run_id) == ""
    assert batch("continue") == ""
    assert_prepared(Store(), expected)
    assert json.loads(batch("status", run_id))["confirmed"] == 0


def test_draft_failure_is_parked_and_another_job_fills_the_target(store, monkeypatch):
    draft = quiet.draft
    attempts = []

    def fail_one(profile, job, facts):
        attempts.append(job.id)
        if job.id == "fictional1":
            raise ValueError("Fictional unsupported package")
        return draft(profile, job, facts)

    monkeypatch.setattr(quiet, "draft", fail_one)
    assert batch("apply", "--quiet", "--count", "2") == ""
    assert batch("continue") == ""
    assert attempts == ["fictional1", "fictional2", "fictional3"]
    assert_prepared(store, ["fictional2", "fictional3"])
    summary = json.loads(batch("status"))
    assert summary["confirmed"] == 0
    run = batches.load_run(store, summary["run_id"])
    assert [(item["job_id"], bool(item["reason"])) for item in run["parked"]] == [
        ("fictional1", True)
    ]


def test_interrupted_in_flight_decision_does_not_consume_a_slot_after_restart(store, monkeypatch):
    draft = quiet.draft
    attempts = []

    def interrupt_second(profile, job, facts):
        attempts.append(job.id)
        if job.id == "fictional2":
            raise KeyboardInterrupt
        return draft(profile, job, facts)

    monkeypatch.setattr(quiet, "draft", interrupt_second)
    interrupted = CliRunner().invoke(app, ["batch", "apply", "--quiet", "--count", "2"])
    assert interrupted.exit_code != 0
    assert_prepared(store, ["fictional1"])
    monkeypatch.setattr(batches, "live_search", lambda *_: pytest.fail("Repeated search"))
    assert batch("continue") == ""
    assert attempts == ["fictional1", "fictional2", "fictional3"]
    assert_prepared(Store(), ["fictional1", "fictional3"])
    state = batches.load_run(store, json.loads(batch("status"))["run_id"])
    assert [row["job_id"] for row in state["parked"]] == ["fictional2"]


def test_permit_installed_after_interrupted_search_does_not_authorize_that_run(
    store, tmp_path, monkeypatch
):
    job = opening(1)

    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(batches, "live_search", interrupt)
    interrupted = CliRunner().invoke(app, ["batch", "apply", "--quiet", "--count", "1"])
    assert interrupted.exit_code != 0
    (checkpoint,) = (store.root / "batches").glob("*/run.json")
    run_id = checkpoint.parent.name
    permit = tmp_path / "fictional.json"
    permit.write_text(
        json.dumps(
            {
                "expires_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
                "min_score": 10.0,
                "max_attempts": 1,
                "rules": [
                    {
                        "company": job.company,
                        "titles": [job.title],
                        "locations": [job.location],
                        "url_prefix": "https://example.org/jobs/",
                        "confirmation_selector": "#done",
                        "confirmation_text": "Fictional employer received",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    batch("permit", str(permit), "--allow-submissions")
    monkeypatch.setattr(batches, "live_search", lambda *_: [job])
    assert batch("continue", run_id) == ""
    assert_prepared(Store(), [job.id])
    assert batches.load_run(store, run_id)["quiet"]["permit"] is None


def record_confirmation(job_id, reference, channel="portal", *extra):
    result = CliRunner().invoke(
        app,
        [
            "applications",
            "receipt",
            "add",
            job_id,
            "--kind",
            "application_id",
            "--value",
            reference,
            "--channel",
            channel,
            *extra,
        ],
    )
    assert result.exit_code == 0, (result.output, result.exception)
    return result.stdout.strip()


def test_only_unique_fresh_board_evidence_can_announce_a_quiet_target(store):
    assert batch("apply", "--count", "2", "--quiet") == ""
    assert (
        record_confirmation("fictional1", "FICTIONAL-OLD", "portal", "--observed-at", "2022-01-01")
        == ""
    )
    assert record_confirmation("fictional1", "FICTIONAL-EMAIL", "email") == ""
    assert json.loads(batch("status"))["confirmed"] == 0
    assert record_confirmation("fictional1", "FICTIONAL-ONE") == ""
    assert record_confirmation("fictional2", "FICTIONAL-ONE") == ""
    assert json.loads(batch("status"))["confirmed"] == 1
    assert (
        record_confirmation("fictional2", "FICTIONAL-TWO", "ats") == "2/2 of applications confirmed"
    )
    assert record_confirmation("fictional2", "FICTIONAL-OTHER") == ""
    assert batch("continue") == ""
    assert json.loads(batch("status"))["stage"] == "complete"


def test_hundred_role_target_with_restart_and_fictional_receipts(store, monkeypatch):
    from careerkit.receipts import build_receipt

    monkeypatch.setattr(batches, "live_search", lambda *_: [opening(i) for i in range(101)])
    assert batch("apply", "--count", "100", "--quiet", "--limit", "200") == ""
    status = json.loads(batch("status"))
    assert status["stage"] == "prepared_only"
    assert status["quiet_outcomes"] == {"prepared_only": 100}
    assert status["portal_attempts"] == status["confirmed"] == 0
    for job_id in status["prepared_ids"][:-1]:
        store.add_receipt(
            build_receipt(
                job_id=job_id, kind="application_id", value=f"TEST-{job_id}", channel="ats"
            )
        )
    assert batch("continue") == ""
    assert json.loads(batch("status"))["confirmed"] == 99
    assert (
        record_confirmation(status["prepared_ids"][-1], "TEST-LAST")
        == "100/100 of applications confirmed"
    )
    assert batch("continue") == ""
    assert json.loads(batch("status"))["confirmed"] == 100


def test_reject_broken_quiet_state_without_restarting_as_interactive(store):
    batch("apply", "--count", "1", "--quiet")
    (path,) = (store.root / "batches").glob("*/run.json")
    data = json.loads(path.read_text())
    data["quiet"]["permit"] = "incorrect"
    path.write_text(json.dumps(data))
    result = CliRunner().invoke(app, ["batch", "continue"])
    assert result.exit_code == 1
    assert "unreadable" in result.output


def test_existing_campaign_can_be_silently_continued_locally_without_overwriting(store):
    state = json.loads(batch("apply", "--count", "2"))
    assert batch("continue", state["run_id"], "--prepare-only") == ""
    assert json.loads(batch("status"))["quiet_outcomes"] == {
        "existing_package": 1,
        "prepared_only": 2,
    }
    assert_prepared(store, ["fictional1", "fictional2", "fictional3"])
    assert CliRunner().invoke(app, ["batch", "next", state["run_id"]]).exit_code == 1


def test_quiet_uses_followed_board_when_catalogue_is_down_and_honors_scope(store, monkeypatch):
    from careerkit.discovery import add_board
    from careerkit.security import FetchError

    add_board(store, "lever", "exampleBoard", "Fictional employer", "fictional")
    calls = []

    def fetch(config, term):
        calls.append((config["provider"], term))
        if config["provider"] == "freehire":
            raise FetchError("Provider HTTP 429")
        return [opening(5).model_copy(update={"title": "Fictional unrelated role"}), opening(1)]

    monkeypatch.setattr(batches, "live_search", fetch)
    assert batch("apply", "--quiet", "--count", "1") == ""
    assert_prepared(store, ["fictional1"])
    assert batch("continue") == ""
    assert calls == [("freehire", "Backend Engineer"), ("lever", "exampleBoard")]
    assert batch("apply", "--quiet", "--count", "2", "--country", "IN") == ""
    assert calls[2:] == [("freehire", "Backend Engineer")]
    assert json.loads(batch("status"))["stage"] == "needs_more_sources"


def test_relisted_role_with_same_application_endpoint_is_never_prepared_twice(store, monkeypatch):
    duplicate = opening(2).model_copy(update={"apply_url": opening(1).apply_url})
    monkeypatch.setattr(batches, "live_search", lambda *_: [opening(1), duplicate, opening(3)])
    batch("apply", "--quiet", "--count", "2")
    assert_prepared(store, ["fictional1", "fictional3"])
    monkeypatch.setattr(batches, "live_search", lambda *_: [duplicate])
    batch("apply", "--quiet", "--count", "1")
    assert json.loads(batch("status"))["stage"] == "needs_more_sources"
    assert_prepared(store, ["fictional1", "fictional3"])
