"""Exercise an isolated submission permit on a fully intercepted fictional board."""

import json
import os
import socket
from datetime import datetime, timedelta, timezone

import pytest
import typer
from typer.testing import CliRunner

from careerkit import batches, portal_browser, quiet
from careerkit.applications import export_package
from careerkit.cli import app
from careerkit.models import Fact, Job, Preferences, Profile, Status
from careerkit.portal import attempt_state
from careerkit.receipts import build_receipt
from careerkit.storage import Store


@pytest.mark.skipif(
    os.environ.get("CAREERKIT_TEST_CHROMIUM") != "1",
    reason="requires optional Playwright and sandboxed Chromium",
)
def test_quiet_campaign_submits_once_and_announces_only_a_candidate_receipt(tmp_path, monkeypatch):
    pytest.importorskip("playwright.sync_api")
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "private"))
    store = Store()
    job = Job(
        id="fictional-quiet",
        title="Backend Engineer",
        company="Fictional Employer",
        location="Fictional City",
        source="greenhouse:fictional",
        source_url="https://example.org/jobs/1",
        apply_url="https://example.org/jobs/1/apply",
        description="Build Python services. Required: Python.",
        required=["Python"],
    )
    store.save_profile(
        Profile(
            name="Fictional Candidate",
            preferences=Preferences(roles=[job.title], locations=[job.location]),
            facts=[
                Fact(category="contact", text="applicant@example.invalid", approved=True),
                Fact(
                    category="experience",
                    text="Built Python services for Fictional Lab.",
                    approved=True,
                ),
                Fact(category="skill", text="Python", approved=True),
            ],
        )
    )
    permit = tmp_path / "fictional-permit.json"
    permit.write_text(
        json.dumps(
            {
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=20)).isoformat(),
                "min_score": 10.0,
                "max_attempts": 1,
                "rules": [
                    {
                        "company": job.company,
                        "titles": [job.title],
                        "locations": [job.location],
                        "url_prefix": "https://example.org/jobs/",
                        "confirmation_selector": "#receipt",
                        "confirmation_text": "Fictional employer received",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    form = """
        <h1>Backend Engineer</h1>
        <form action="/jobs/1/apply" method="post" enctype="multipart/form-data">
          <label>Full name <input name="candidate" required></label>
          <label>Email <input type="email" name="email" required></label>
          <label>Resume <input type="file" name="resume" required></label>
          <button type="submit">Submit application</button>
        </form>
    """
    writes = []

    def intercept(route):
        request = route.request
        if request.url != job.apply_url:
            route.abort()
        elif request.method == "GET":
            route.fulfill(content_type="text/html", body=form)
        elif request.method == "POST":
            writes.append(request.url)
            route.fulfill(
                content_type="text/html", body='<p id="receipt">Fictional employer received</p>'
            )
        else:
            route.abort()

    def resolve(host, port, **kwargs):
        assert host == "example.org"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    def unexpected_prompt(*args, **kwargs):
        pytest.fail("The isolated quiet campaign unexpectedly prompted for input")

    outside = job.model_copy(
        update={
            "id": "outside",
            "company": "Fictional Regional Employer",
            "source_url": "https://example.org/jobs/2",
            "apply_url": "https://example.org/jobs/2/apply",
        }
    )
    monkeypatch.setattr(batches, "live_search", lambda *_: [outside, job])
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(portal_browser, "_router", lambda *_: intercept)
    monkeypatch.setattr(typer, "confirm", unexpected_prompt)
    monkeypatch.setattr(typer, "prompt", unexpected_prompt)
    runner = CliRunner()

    def batch(*args):
        result = runner.invoke(app, ["batch", *args], input="")
        assert result.exit_code == 0, (result.output, result.exception)
        return result.stdout.strip()

    batch("permit", str(permit), "--allow-submissions")
    assert not writes
    assert batch("apply", "--count", "1", "--quiet") == ""
    (run,) = (store.root / "batches").glob("*/run.json")
    run_id = run.parent.name
    assert writes == [job.apply_url]
    saved = json.loads(run.read_text())
    assert saved["quiet"]["jobs"]["outside"]["stage"] == "outside_permit"
    with pytest.raises(ValueError, match="No application draft"):
        store.package("outside")
    assert [r["kind"] for r in store.reviews(job.id, 1)] == ["deterministic", "delegated"]
    with pytest.raises(ValueError):
        export_package(store, job.id, version=1)
    with store.connect() as db, pytest.raises(ValueError, match="limit reached"):
        quiet.check_quota(store, db, saved["quiet"]["permit"])
    assert attempt_state(store, job.id)["state"] == "acknowledgement_observed"
    assert not store.receipts(job.id)
    assert not store.applications(Status.applied)
    assert batch("continue", run_id) == ""
    batch("revoke-permit")
    with pytest.raises(ValueError, match="No campaign permit"):
        quiet.verify_package(store, store.package(job.id), saved["quiet"]["permit"])

    store.add_receipt(
        build_receipt(
            job_id=job.id, channel="portal", kind="application_id", value="FICTIONAL-QUIET-1"
        )
    )
    assert batch("continue", run_id) == "1/1 of applications confirmed"
    assert batch("continue", run_id) == ""
    assert writes == [job.apply_url]
