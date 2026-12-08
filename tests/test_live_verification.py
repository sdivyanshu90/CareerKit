"""Local-only fictional employer pages, resolved entirely by Playwright routing."""

import time

import pytest

from careerkit.browser import wait_for_attachment
from careerkit.live_verification import VerificationHandoff


@pytest.fixture
def browser_context():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        try:
            launched = pw.chromium.launch(chromium_sandbox=True)
        except api.Error as error:
            if "Executable doesn't exist" in str(error):
                pytest.skip("Install Chromium to run live handoff regression tests")
            raise
        with launched as browser:
            context = browser.new_context()
            context.route(
                "**/*",
                lambda route: route.fulfill(body="<body>Ready</body>", content_type="text/html"),
            )
            yield context


def page_at(context, url):
    page = context.new_page()
    page.goto(url)
    return page


def acknowledged(page, body):
    return body == "Employer received application"


def test_attachment_survives_control_replacement_without_accepting_unrelated_text(browser_context):
    page = page_at(browser_context, "https://fictional.example/jobs/7")
    page.set_content("""
        <div>Sample.pdf</div>
        <section id="resume"><input id="upload" type="file"><b hidden>Sample.pdf</b></section>
    """)
    widget = page.locator("#resume")
    upload = widget.locator("#upload")
    with pytest.raises(TimeoutError):
        wait_for_attachment(widget, "#upload", "Sample.pdf", timeout=0.15)
    upload.set_input_files({"name": "Sample.pdf", "mimeType": "application/pdf", "buffer": b"%PDF"})
    assert wait_for_attachment(widget, "#upload", "Sample.pdf") == "file_input"
    with pytest.raises(ValueError, match="differs"):
        wait_for_attachment(widget, "#upload", "Different.pdf")
    upload.evaluate("""
        el => {
            const name = el.files[0].name, widget = el.parentElement;
            el.remove();
            setTimeout(() => {
                const badge = document.createElement("span");
                badge.textContent = name;
                widget.append(badge);
            }, 80);
        }
    """)
    assert wait_for_attachment(widget, "#upload", "Sample.pdf", timeout=1) == "visible_filename"
    with pytest.raises(TimeoutError):
        wait_for_attachment(widget, "#upload", "Different.pdf", timeout=0.15)


def fixture_html(fields):
    return (
        "<dialog open>Verification code"
        + fields
        + """<button onclick="document.body.innerText='Employer received application'">Verify code</button></dialog>"""
    )


@pytest.mark.parametrize("count", [1, 6, 8])
def test_late_challenge_and_late_code_keeps_same_tab(browser_context, count):
    page = page_at(browser_context, "https://fictional.example/jobs/7")
    flow = VerificationHandoff(page)
    pin = "12345678" if count in (1, 8) else "123456"
    fields = (
        '<input autocomplete="one-time-code">' if count == 1 else '<input maxlength="1">' * count
    )
    page.evaluate("html=>setTimeout(()=>document.body.innerHTML=html,150)", fixture_html(fields))
    events = []

    def read():
        time.sleep(0.15)
        return pin

    assert flow.wait(acknowledged, events.append, timeout=4, poll=0.03, read_code=read) == page
    assert events == ["verification_pending", "code_requested", "code_entered"]
    with pytest.raises(RuntimeError):
        flow.wait(acknowledged, events.append)


def test_new_tab_and_wrong_origin(browser_context):
    page = page_at(browser_context, "https://fictional.example/jobs/7")
    previous = page_at(browser_context, "https://fictional.example/old")
    for tab in [previous]:
        tab.set_content(fixture_html('<input autocomplete="one-time-code">'))
    flow = VerificationHandoff(page)
    hostile = page_at(browser_context, "https://different.example/challenge")
    hostile.set_content(fixture_html('<input autocomplete="one-time-code">'))
    with page.expect_popup() as other:
        page.evaluate("window.open('/jobs/8/verification')")
    other.value.set_content(fixture_html('<input autocomplete="one-time-code">'))
    with page.expect_popup() as opened:
        page.evaluate("window.open('/jobs/7/verification')")
    fresh = opened.value
    fresh.set_content(fixture_html('<input autocomplete="one-time-code">'))
    assert (
        flow.wait(acknowledged, lambda _: None, timeout=4, poll=0.05, read_code=lambda: "123456")
        == fresh
    )
    for tab in [previous, hostile, other.value]:
        assert tab.locator("input").input_value() == ""


def test_ambiguous_challenge_signals_pending_without_demanding_or_entering_code(browser_context):
    page = page_at(browser_context, "https://fictional.example/jobs/7")
    flow = VerificationHandoff(page)
    page.set_content("<dialog open>Enter the security code <input><input></dialog>")
    events = []
    assert (
        flow.wait(
            acknowledged,
            events.append,
            timeout=0.6,
            poll=0.05,
            read_code=lambda: pytest.fail("Unexpected code request"),
        )
        is None
    )
    assert events == ["verification_pending", "handoff_expired"]
    assert not page.is_closed()


def test_unrelated_code_fields_and_explicit_rejection(browser_context):
    page = page_at(browser_context, "https://fictional.example/jobs/7")
    flow = VerificationHandoff(page)
    page.set_content(
        '<dialog open>Enter your verification code<input aria-label="Postal code"></dialog>'
    )
    page.evaluate("setTimeout(()=>document.body.innerText='Incorrect verification code',400)")
    events = []
    assert (
        flow.wait(
            acknowledged,
            events.append,
            timeout=3,
            poll=0.03,
            read_code=lambda: pytest.fail("Should not request code"),
        )
        is None
    )
    assert events == ["verification_pending", "employer_rejected"]


def test_foreign_and_other_requisition_never_receive_code(browser_context):
    root = page_at(browser_context, "https://fictional.example/jobs/7")
    flow = VerificationHandoff(root)
    for target in ["https://elsewhere.example/jobs/7/verify", "/jobs/9/verification"]:
        with root.expect_popup() as opened:
            root.evaluate("url=>window.open(url)", target)
        opened.value.set_content(fixture_html('<input autocomplete="one-time-code">'))
    events = []
    assert (
        flow.wait(
            acknowledged,
            events.append,
            timeout=0.4,
            poll=0.04,
            read_code=lambda: pytest.fail("wrong page"),
        )
        is None
    )
    assert events == ["handoff_expired"]
