"""Exercise the CLI and SQLite ledger end to end against a fictional HTTPS board."""

import hashlib
import json
import os
import socket

import pytest
from typer.testing import CliRunner

from careerkit import batches, portal_browser
from careerkit.cli import app
from careerkit.models import Fact, Job, Profile, Status
from careerkit.portal import attempt_state
from careerkit.storage import Store

FORM_URL = "https://fictional.example.invalid/jobs/1/apply"
FORM = """
<form>
  <label>Full name <input name="candidate" required></label>
  <label>Email <input name="email" type="email" required></label>
  <label>Resume <input name="resume" type="file" required></label>
  <label>Cover letter <input name="letter" type="file"></label>
  <button type="submit">Submit application</button>
</form>
<div id="success" hidden>Application received</div>
<script>
  document.querySelector("form").onsubmit = async event => {
    event.preventDefault();
    const fields = event.target.elements;
    const pdf = await fields.resume.files[0].arrayBuffer();
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", pdf));
    const result = await fetch("/jobs/1/submit", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        name: fields.candidate.value, email: fields.email.value,
        resume: Array.from(digest, b => b.toString(16).padStart(2, "0")).join(""),
        letters: fields.letter.files.length
      })
    });
    if (result.ok) document.querySelector("#success").hidden = false;
  };
</script>
"""


@pytest.mark.skipif(
    os.environ.get("CAREERKIT_TEST_CHROMIUM") != "1",
    reason="requires optional Playwright and sandboxed Chromium",
)
def test_campaign_from_search_through_browser_and_candidate_receipt(tmp_path, monkeypatch):
    pytest.importorskip("playwright.sync_api")
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "store"))
    store = Store()
    store.save_profile(
        Profile(
            name="Fictional Candidate",
            facts=[
                Fact(
                    id="email", category="contact", text="applicant@example.invalid", approved=True
                ),
                Fact(id="skill", category="skill", text="Built Python services.", approved=True),
            ],
        )
    )
    job = Job(
        id="fictional1",
        title="Backend Engineer",
        company="Fictional Employer",
        source="greenhouse:fictional",
        source_url="https://fictional.example.invalid/jobs/1",
        apply_url=FORM_URL,
        description="Backend role. Required: Python.",
        required=["Python"],
    )
    monkeypatch.setattr(batches, "live_search", lambda *_: [job])
    submissions = []

    def resolve(host, port, **kwargs):
        assert host == "fictional.example.invalid"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    def intercept(route):
        request = route.request
        if request.url == FORM_URL and request.method == "GET":
            route.fulfill(status=200, content_type="text/html", body=FORM)
        elif (
            request.url == "https://fictional.example.invalid/jobs/1/submit"
            and request.method == "POST"
        ):
            submissions.append(request.post_data_json)
            route.fulfill(status=201, body="accepted")
        else:
            route.abort()

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(portal_browser, "_router", lambda *_: intercept)
    runner = CliRunner()

    def run(*args, answer=None):
        result = runner.invoke(app, list(args), input=answer)
        assert result.exit_code == 0, (result.output, result.exception)
        return result.stdout

    start = json.loads(run("batch", "apply", "--query", "backend", "--count", "1"))
    run_id = start["run_id"]
    assert start["current_job_id"] == job.id
    assert start["confirmed"] == 0
    assert store.reviews(job.id, 1)[-1]["kind"] == "deterministic"
    run("applications", "approve", job.id, "--version", "1", answer="y\n")
    run("batch", "next", run_id)
    (pdf,) = (store.root / "applications" / job.id / "v1").glob("export-*/resume.pdf")
    planned = json.loads(
        run(
            "batch",
            "portal",
            run_id,
            job.id,
            "--confirmation-selector",
            "#success",
            "--confirmation-text",
            "Application received",
        )
    )
    assert not submissions
    authorization = [
        "batch",
        "submit",
        run_id,
        job.id,
        "--plan-sha256",
        planned["plan_sha256"],
        "--review-sha256",
        planned["review_sha256"],
        "--note",
        "Fictional candidate approved this exact form.",
        "--yes",
    ]
    attempt = run(*authorization, answer="y\n")
    assert "pre_submit_review" in attempt
    assert submissions == [
        {
            "name": "Fictional Candidate",
            "email": "applicant@example.invalid",
            "resume": hashlib.sha256(pdf.read_bytes()).hexdigest(),
            "letters": 0,
        }
    ]
    assert attempt_state(store, job.id)["state"] == "acknowledgement_observed"
    assert not store.receipts(job.id) and not store.applications(Status.applied)
    pending = json.loads(run("batch", "status", run_id))
    assert pending["confirmed"] == 0 and pending["remaining"] == 1
    assert runner.invoke(app, authorization, input="y\n").exit_code != 0
    assert len(submissions) == 1

    run(
        "applications",
        "receipt",
        "add",
        job.id,
        "--kind",
        "application_id",
        "--value",
        "FICTIONAL-BOARD-RECEIPT-1",
        "--channel",
        "portal",
        "--package-version",
        "1",
    )
    complete = json.loads(run("batch", "next", run_id))
    assert complete["confirmed"] == complete["target"] == 1
    assert complete["remaining"] == 0 and complete["current_job_id"] is None
    assert Store().applications(Status.applied)[0]["job_id"] == job.id
    assert len(submissions) == 1
