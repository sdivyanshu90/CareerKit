"""Fictional browser and one-use application handoff regression tests."""

import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from typer.testing import CliRunner

from careerkit import browser
from careerkit.models import Job, Status
from careerkit.security import Response
from careerkit.storage import Store, restore_backup


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "private"))
    store = Store()
    posting, _ = store.save_job(
        Job(
            company="Fictional Software",
            title="Developer",
            description="An invented test job.",
            source_url="https://example.org/jobs/one",
        )
    )
    return store, posting


def test_single_otp_under_concurrent_requests_and_restart(job):
    store, posting = job

    def try_request(_):
        try:
            return browser.advance_otp(Store(), posting.id, "request_reserved")["session"]
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        granted = list(filter(None, pool.map(try_request, range(12))))
    assert len(granted) == 1
    assert browser.otp_state(Store(), posting.id)["session"] == granted[0]
    with pytest.raises(ValueError, match="original OTP"):
        browser.advance_otp(store, posting.id, "use_reserved", "wrong-session")

    def try_use(_):
        try:
            return browser.advance_otp(Store(), posting.id, "use_reserved", granted[0])["state"]
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert list(filter(None, pool.map(try_use, range(12)))) == ["use_reserved"]
    browser.advance_otp(store, posting.id, "verified", granted[0])
    with pytest.raises(ValueError):
        browser.advance_otp(Store(), posting.id, "request_reserved")
    assert all(event["status"] == "discovered" for event in store.history(posting.id))
    assert not store.receipts(posting.id)


def test_uncertain_or_expired_blocks_only_that_job_and_survives_backup(job, tmp_path):
    store, posting = job
    session = browser.advance_otp(store, posting.id, "request_reserved")["session"]
    browser.advance_otp(store, posting.id, "uncertain", session)
    backup = tmp_path / "copy.sqlite3"
    store.backup(backup)
    restored = Store(restore_backup(backup, tmp_path / "restored"))
    for operation in ("request_reserved", "use_reserved", "verified"):
        with pytest.raises(ValueError):
            browser.advance_otp(restored, posting.id, operation, session)
    second, _ = restored.save_job(
        Job(company="Fictional Two", title="Engineer", description="A different invented role.")
    )
    assert browser.otp_state(restored, second.id) == {"state": "unused"}
    another = browser.advance_otp(restored, second.id, "request_reserved")
    assert another["session"] != session
    browser.advance_otp(restored, second.id, "expired", another["session"])


def test_previously_submitted_job_cannot_start_a_new_attempt(job):
    store, posting = job
    store.status(posting.id, Status.applied)
    store.status(posting.id, Status.shortlisted)
    with pytest.raises(ValueError, match="already submitted"):
        browser.advance_otp(store, posting.id, "request_reserved")
    assert browser.otp_state(store, posting.id)["state"] == "unused"


def test_cli_prompts_before_reserving_and_accepts_no_code_argument(job):
    _, posting = job
    runner = CliRunner()
    args = ["otp-start", posting.id]
    assert runner.invoke(browser.browser_cli, args, input="n\n").exit_code != 0
    assert browser.otp_state(Store(), posting.id) == {"state": "unused"}
    start = runner.invoke(browser.browser_cli, [*args, "--yes"])
    assert start.exit_code == 0
    session = json.loads(start.output)["session"]
    assert (
        runner.invoke(
            browser.browser_cli, ["otp-use", posting.id, session, "example-code"]
        ).exit_code
        != 0
    )
    assert browser.otp_state(Store(), posting.id)["state"] == "request_reserved"
    assert (
        runner.invoke(browser.browser_cli, ["otp-use", posting.id, session, "--yes"]).exit_code == 0
    )
    assert (
        runner.invoke(
            browser.browser_cli, ["otp-finish", posting.id, session, "verified"]
        ).exit_code
        == 0
    )


HTML = """
<form action="https://sink.example/submit">
<label for="mail">Contact email</label><input type="email" id="mail" required value="private_value">
<label>Verification code<input autocomplete="one-time-code" required></label>
<p id="name-label">Preferred name</p><input aria-labelledby="name-label" oninput="unsafe_action()">
<section hidden><input name="hidden-name"></section>
<aside hidden><div><input></div></aside>
<img src="http://127.0.0.1" onerror="unsafe_action()"><script>unsafe_action()</script>
<iframe src="https://hcaptcha.example"></iframe>
<textarea>private_text</textarea><input type="hidden" value="private_key">
<div class="application-question"><div class="application-label">Notice period ✱</div>
<div><input placeholder="Type your response"></div></div>
</form>
"""


def test_inspection_scrubs_active_markup_and_field_values():
    markup, human_gate, links = browser._snapshot(
        Response("https://example.org", HTML, "text/html")
    )
    assert human_gate
    assert links == []
    assert 'for="mail"' in markup and "one-time-code" in markup
    for payload in ("127.0.0.1", "https://sink", "unsafe_action", "private_", "iframe"):
        assert payload not in markup


def test_offers_only_same_site_application_links_for_explicit_inspection():
    html = """<a href="apply">Apply for this job</a>
        <a href="#application">Apply in this page</a>
        <a href="http://localhost">Apply elsewhere</a><a href="/about">About</a>"""
    _, _, links = browser._snapshot(Response("https://example.org/jobs/one/", html, "text/html"))
    assert links == ["https://example.org/jobs/one/apply"]


def test_inspection_uses_safe_public_get_and_robots(job, monkeypatch):
    _, posting = job
    seen = []

    def get(url, *, respect_robots):
        seen.append((url, respect_robots))
        return Response(url, HTML, "text/html")

    monkeypatch.setattr(browser, "safe_fetch", get)
    monkeypatch.setattr(browser, "inspect_form", lambda response, limit: {"url": response.url})
    result = CliRunner().invoke(browser.browser_cli, ["inspect", posting.id])
    assert result.exit_code == 0
    assert seen == [(posting.source_url, True)]


@pytest.mark.parametrize("url", ["file:///private/cv.pdf", "https://localhost/jobs/1"])
def test_handoff_rejects_unsafe_override(job, url):
    _, posting = job
    result = CliRunner().invoke(browser.browser_cli, ["handoff", posting.id, "--url", url])
    assert result.exit_code != 0
    assert "open_in_browser" not in result.output


@pytest.mark.skipif(
    os.environ.get("CAREERKIT_TEST_CHROMIUM") != "1",
    reason="requires optional Playwright and a sandboxed Chromium installation",
)
def test_actual_chromium_reads_bounded_fictional_form():
    summary = browser.inspect_form(Response("https://example.org/job", HTML, "text/html"), limit=2)
    assert summary["inspection"] == "static_fields" and summary["verification_marker"]
    assert summary["visible_fields"] == 5 and summary["omitted_fields"] == 3
    assert summary["fields"] == [
        {"label": "Contact email", "type": "email", "required": True},
        {"label": "Verification code", "type": "text", "required": True},
    ]
    assert summary["otp_field_detected"] is True
    assert "private_" not in json.dumps(summary)
    full = browser.inspect_form(Response("https://example.org/job", HTML, "text/html"))
    assert full["fields"][-1] == {"label": "Notice period ✱", "type": "text", "required": True}


def test_candidate_browser_tab_is_opt_in_and_uses_validated_url(job, monkeypatch):
    _, posting = job
    checked, opened = [], []
    monkeypatch.setattr(browser, "validate_url", lambda url: checked.append(url))
    monkeypatch.setattr("webbrowser.open_new_tab", lambda url: not opened.append(url))
    runner = CliRunner()
    for args, expected in [([], False), (["--open"], True)]:
        result = runner.invoke(browser.browser_cli, ["handoff", posting.id, *args])
        assert result.exit_code == 0, result.output
        assert json.loads(result.output)["opened"] is expected
    assert checked == [posting.source_url] * 2 and opened == [posting.source_url]


@pytest.mark.skipif(
    os.environ.get("CAREERKIT_TEST_CHROMIUM") != "1",
    reason="requires optional Playwright and a sandboxed Chromium installation",
)
def test_segmented_verification_preserves_original_tab_handoff():
    boxes = "".join(
        f'<input maxlength="1" aria-label="Digit {i} of 8" value="private_fixture_value">'
        for i in range(1, 9)
    )

    def summary(markup):
        return browser.inspect_form(Response("https://example.org/role", markup, "text/html"), 1)

    aria = (
        '<form><span id="what">Email security code</span><div role="group" aria-describedby="what">'
    )
    grouped = summary(aria + boxes + "</div></form>")
    assert grouped["otp_field_detected"] and grouped["omitted_fields"] == 7
    assert (
        "original employer tab" in grouped["otp_handoff"] and "otp-start" in grouped["otp_handoff"]
    )
    assert "private_fixture_value" not in json.dumps(grouped)
    assert summary("<form><h2>Check your email</h2>" + boxes + "</form>")["otp_field_detected"]
    postal = summary("<form><h2>Postal code</h2>" + boxes + "</form>")
    assert not postal["otp_field_detected"] and "otp_handoff" not in postal
