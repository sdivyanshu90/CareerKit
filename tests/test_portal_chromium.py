"""Optional real-Chromium checks using only intercepted fictional responses."""

import hashlib
import json
import os
from contextlib import nullcontext
from pathlib import Path

import pytest

import careerkit.portal_browser as browser
from careerkit.portal import (
    Confirmation,
    PlannedField,
    PortalPlan,
    Source,
    StepPlan,
    Wait,
    build_review,
    descriptor_digest,
)
from careerkit.portal_browser import PortalBrowserError, _descriptor, _fill_field, execute
from careerkit.security import Target
from careerkit.storage import Store

URL = "https://example.org/jobs/one/apply"
SECOND_URL = "https://example.org/jobs/one/details"
SECRET = "fictional-chromium-secret"
HTML = """
<form id="application">
  <label>Email <input type="email" name="email" required value="private-prefill@example.invalid"></label>
  <label>Password <input type="password" name="password" required value="private-prefill-secret"></label>
  <label>Resume <input type="file" name="resume" required></label>
  <label>Work authorization confirmed <input type="checkbox" name="authorization" required></label>
  <label>Level <select name="level" required>
    <option value="junior">Junior</option><option value="senior">Senior</option>
  </select></label>
  <fieldset><legend>Choice</legend>
    <label>Yes <input type="radio" name="choice" value="yes"></label>
    <label>No <input type="radio" name="choice" value="no" checked></label>
  </fieldset>
  <button type="button" id="submit" onclick="document.cookie='fictional-chromium-cookie;path=/';document.getElementById('confirmation').hidden=false">Submit application</button>
</form>
<div id="confirmation" hidden>Employer received application FICT-CHROMIUM</div>
"""

pytestmark = pytest.mark.skipif(
    os.environ.get("CAREERKIT_TEST_CHROMIUM") != "1",
    reason="requires optional Playwright and a sandboxed Chromium installation",
)


@pytest.fixture
def chromium_page():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(headless=True, chromium_sandbox=True)
        page = instance.new_context().new_page()
        yield page
        instance.close()


def pinned_target(url):
    return Target(url=url, host="example.org", address="93.184.216.34", path="/")


def candidate(value):
    return Source(
        kind="candidate",
        value=value,
        note="Fictional candidate approved this value",
        approved=True,
    )


def inspect_fictional_descriptor():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(headless=True, chromium_sandbox=True)
        page = instance.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(status=200, content_type="text/html", body=HTML),
        )
        page.goto(URL)
        descriptor = _descriptor(page)
        page.locator('input[name="email"]').evaluate(
            "element => { element.labels[0].textContent = 'Changed email'; }"
        )
        changed = _descriptor(page)
        instance.close()
    return descriptor, changed


def test_real_chromium_executes_fictional_form_without_leaking_values(tmp_path, monkeypatch):
    descriptor, changed = inspect_fictional_descriptor()
    serialized_descriptor = json.dumps(descriptor.model_dump(mode="json"))
    assert "private-prefill" not in serialized_descriptor
    assert descriptor.form_count == 1
    assert {field.type for field in descriptor.fields} == {
        "email",
        "password",
        "file",
        "checkbox",
        "select-one",
        "radio",
    }
    assert all(field.group == "choice" for field in descriptor.fields if field.type == "radio")
    select = next(field for field in descriptor.fields if field.type == "select-one")
    assert {option.value for option in select.options} == {"junior", "senior"}
    assert descriptor_digest(changed) != descriptor_digest(descriptor)

    store = Store(tmp_path / "state")
    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"fictional chromium resume")
    resume_sha = hashlib.sha256(resume.read_bytes()).hexdigest()
    planned = []
    values = {}
    for captured in descriptor.fields:
        if captured.type == "email":
            source = candidate("fictional@example.invalid")
            value = "fictional@example.invalid"
        elif captured.type == "password":
            source = Source(kind="secret", prompt="Fictional hidden password")
            value = None
        elif captured.type == "file":
            source = Source(kind="file", path=str(resume), sha256=resume_sha)
            value = str(resume)
        elif captured.type == "checkbox":
            source = candidate("true")
            value = "true"
        elif captured.type == "select-one":
            source = candidate("junior")
            value = "junior"
        elif captured.type == "radio":
            source = candidate("yes")
            value = "yes"
        else:
            raise AssertionError(f"Unexpected fictional field type: {captured.type}")
        planned.append(PlannedField(**captured.model_dump(), source=source))
        values[captured.key] = value
    action = next(action for action in descriptor.actions if action.label == "Submit application")
    step = StepPlan(
        url=URL,
        form_sha256=descriptor_digest(descriptor),
        fields=planned,
        action_selector=action.selector,
        wait=Wait(
            confirmation=Confirmation(
                selector="#confirmation", text_contains="Employer received application"
            )
        ),
    )
    plan = PortalPlan(
        job_id="fictional-chromium",
        package_version=1,
        package_sha256="2" * 64,
        export_directory=str(tmp_path / "export"),
        allowed_urls=[URL],
        allowed_origins=["https://example.org"],
        steps=[step],
    )
    review = build_review(plan, {0: values})
    finishes = []
    monkeypatch.setattr(browser, "verify_reservation", lambda *args: None)
    monkeypatch.setattr(
        browser,
        "reserve_submission",
        lambda *args: {
            "attempt_id": "fictional-chromium-attempt",
            "values": {0: values},
            "review": review,
            "context": {},
        },
    )
    monkeypatch.setattr(
        browser,
        "finish_submission",
        lambda store, plan, attempt_id, state, **kwargs: finishes.append(
            {"state": state, **kwargs}
        ),
    )

    original_router = browser._router

    def fictional_router(allowed_urls, allowed_origins, validator):
        guard = original_router(allowed_urls, allowed_origins, validator)

        def handle(route):
            class Proxy:
                def __init__(self):
                    self.request = route.request
                    self.allowed = False

                def abort(self):
                    route.abort()

                def continue_(self):
                    self.allowed = True

            proxy = Proxy()
            guard(proxy)
            if proxy.allowed:
                route.fulfill(status=200, content_type="text/html", body=HTML)

        return handle

    monkeypatch.setattr(browser, "_router", fictional_router)
    original_fill = browser._fill_field
    filled = []

    def checked_fill(page, field, value, secret):
        original_fill(page, field, value, secret)
        if secret:
            assert page.locator(field.selector).input_value() == SECRET
            filled.append((field.key, "secret-verified"))
        else:
            filled.append((field.key, "verified"))

    monkeypatch.setattr(browser, "_fill_field", checked_fill)
    reviews = []

    def approve(event):
        reviews.append(event)
        return True

    result = execute(
        store,
        plan,
        "plan-sha",
        "review-sha",
        "Fictional attempt approval",
        str(store.root / "browser-profiles" / "dedicated"),
        secret_reader=lambda prompt: SECRET,
        before_action=approve,
        timeout=10_000,
        url_validator=pinned_target,
    )
    assert result["state"] == "acknowledgement_observed"
    assert len(filled) == len(descriptor.fields)
    assert ("password", "secret-verified") in filled
    assert finishes[0]["state"] == "acknowledgement_observed"
    password_key = next(field.key for field in descriptor.fields if field.type == "password")
    review_fields = reviews[0]["review"]["steps"][0]["fields"]
    password_review = next(field for field in review_fields if field["key"] == password_key)
    assert password_review["value"] == "[hidden runtime input]"
    serialized = json.dumps(result) + json.dumps(reviews) + json.dumps(finishes)
    assert SECRET not in serialized
    assert "private-prefill" not in serialized
    confirmation = Path(result["confirmation_path"]).read_text()
    assert "Employer received application FICT-CHROMIUM" in confirmation
    assert SECRET not in confirmation
    profile = store.root / "browser-profiles" / "dedicated"
    for path in profile.rglob("*"):
        if path.is_file():
            contents = path.read_bytes()
            assert SECRET.encode() not in contents
            assert b"fictional-chromium-cookie" not in contents


def test_real_chromium_stops_for_captcha_and_multi_select(chromium_page):
    chromium_page.set_content(
        '<form><label>Choices <select multiple><option value="one">One</option></select></label></form>'
    )
    descriptor = _descriptor(chromium_page)
    multiple = next(field for field in descriptor.fields if field.type == "select-multiple")
    assert multiple.options[0].value == "one"
    planned = PlannedField(**multiple.model_dump(), source=candidate("one"))
    with pytest.raises(PortalBrowserError) as caught:
        _fill_field(chromium_page, planned, "one", False)
    assert caught.value.code == "unsupported_field"
    chromium_page.set_content('<div class="g-recaptcha">Fictional challenge</div>')
    with pytest.raises(PortalBrowserError) as caught:
        browser._reject_captcha(chromium_page)
    assert caught.value.code == "captcha_required"


def test_real_chromium_wait_for_url_accepts_exact_predicate(chromium_page):
    def fulfill(route):
        route.fulfill(status=200, content_type="text/html", body="<p>Fictional page</p>")

    chromium_page.route("https://example.org/**", fulfill)
    chromium_page.goto(URL)
    chromium_page.evaluate("url => setTimeout(() => { location.href = url; }, 50)", SECOND_URL)
    chromium_page.wait_for_url(lambda current: current == SECOND_URL, timeout=5000)
    assert chromium_page.url == SECOND_URL


def test_dynamic_form_rechecks_field_value_and_destination(chromium_page):
    page = chromium_page
    page.route(
        "**/*",
        lambda route: route.fulfill(
            status=200,
            content_type="text/html",
            body="""
            <template><form method="post" action="/jobs/one/submit">
              <label>Name <input name="candidate" required
                oninput="document.querySelector('button').disabled=false"></label>
              <label>Country <select name="country"><option value="">Choose</option>
                <option value="fictional">Fictional</option></select></label>
              <label>Cover letter <input type="file" name="letter"></label>
              <button disabled>Submit application</button>
            </form></template>
            <script>setTimeout(() => document.body.append(
                document.querySelector("template").content.cloneNode(true)), 100)</script>""",
        ),
    )
    page.goto(URL)
    browser._wait_for_form(page, 3000)
    captured = _descriptor(page)
    assert captured.actions[0].destination == "https://example.org/jobs/one/submit"
    assert captured.actions[0].method == "post"
    name, country, letter = captured.fields
    assert name.name == "candidate" and country.options[0].value == ""
    values = {name.key: "Fictional", country.key: None, letter.key: None}
    fields = [
        PlannedField(
            **field.model_dump(),
            source=candidate("Fictional") if field is name else Source(kind="blank"),
        )
        for field in captured.fields
    ]
    step = StepPlan(
        url=URL,
        form_sha256=descriptor_digest(captured),
        fields=fields,
        action_selector=captured.actions[0].selector,
        action=captured.actions[0],
        wait=Wait(confirmation=Confirmation(selector="#result", text_contains="Received")),
    )
    for field in fields:
        _fill_field(page, field, values[field.key], False)
    browser._check_populated(page, step, values)
    page.locator(name.selector).fill("Different value")
    with pytest.raises(PortalBrowserError, match="Value changed"):
        browser._check_populated(page, step, values)
    page.locator(name.selector).fill("Fictional")
    page.locator("form").evaluate("el => el.action='/other'")
    with pytest.raises(PortalBrowserError, match="destination changed"):
        browser._check_populated(page, step, values)


def test_hidden_inputs_cannot_shadow_native_form_destination_or_method(chromium_page):
    html = """
        <form action="/jobs/one/applications" method="POST">
          <input type="hidden" name="action" value="fictional-hidden-action">
          <input type="hidden" name="method" value="fictional-hidden-method">
          <label>Name <input name="candidate"></label>
          <button type="submit">Submit application</button>
          <button type="submit" formaction="/jobs/one/preview">Preview</button>
        </form>
    """
    chromium_page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html))
    chromium_page.goto(URL)
    captured = _descriptor(chromium_page)
    submit, preview = captured.actions
    assert submit.method == preview.method == "post"
    assert submit.destination == "https://example.org/jobs/one/applications"
    assert preview.destination == "https://example.org/jobs/one/preview"
    assert "fictional-hidden" not in captured.model_dump_json()


@pytest.fixture
def application_with_inactive_forms(chromium_page):
    """Include controls associated through HTML's form attribute, outside the form."""
    html = """
        <form id="filters" hidden><label>Filter <input name="filter"></label>
          <button>Search</button>
        </form>
        <form id="auxiliary"><input type="hidden" name="state"></form>
        <form id="application" method="post" action="/jobs/one/apply">
          <label>Name <input name="candidate" required></label>
        </form>
        <button form="application" type="submit">Submit application</button>
    """
    chromium_page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html))
    chromium_page.goto(URL)
    assert chromium_page.evaluate("document.forms.length") == 3
    return chromium_page


def test_native_drop_zone_requires_a_visible_label_in_its_own_form(chromium_page, tmp_path):
    page = chromium_page
    page.set_content("""
        <form id="apply">
          <label for="cv">Drop your résumé here</label>
          <input type="file" id="cv" name="resume" style="display:none">
          <input type="file" id="unlabelled" hidden>
          <label for="concealed" hidden>Other upload</label>
          <input type="file" id="concealed" hidden>
          <label for="foreign">Other form</label>
          <label for="disabled">Disabled</label><input id="disabled" type="file" disabled hidden>
          <label for="secret">Hidden text</label><input type="text" id="secret" hidden>
          <button>Apply</button>
        </form>
        <form hidden><input type="file" id="foreign" hidden></form>
    """)
    # set_content keeps the fixture's original URL, which may be about:blank.
    before = _descriptor(page)
    (control,) = before.fields
    assert before.form_count == 1
    assert control.name == "resume" and control.label == "Drop your résumé here"
    resume = tmp_path / "fictional.pdf"
    resume.write_bytes(b"fictional attachment")
    field = PlannedField(
        **control.model_dump(),
        source=Source(
            kind="file", path=str(resume), sha256=hashlib.sha256(resume.read_bytes()).hexdigest()
        ),
    )
    _fill_field(page, field, str(resume), False)
    assert _descriptor(page) == before
    assert page.locator("#cv").evaluate("el => el.files.length") == 1
    assert page.locator("#foreign").evaluate("el => el.files.length") == 0
    page.locator('label[for="cv"]').evaluate("el => el.hidden = true")
    assert _descriptor(page).fields == []


def test_only_active_native_form_is_bound_and_hidden_form_reactivation_stops_review(
    application_with_inactive_forms,
):
    page = application_with_inactive_forms
    captured = _descriptor(page)
    assert captured.form_count == 1
    (name,) = captured.fields
    (submit,) = captured.actions
    assert name.name == "candidate" and submit.label == "Submit application"
    assert submit.method == "post" and submit.destination == URL
    field = PlannedField(**name.model_dump(), source=candidate("Fictional Candidate"))
    step = StepPlan(
        url=URL,
        form_sha256=descriptor_digest(captured),
        fields=[field],
        action_selector=submit.selector,
        action=submit,
        wait=Wait(confirmation=Confirmation(selector="#done", text_contains="Received")),
    )
    values = {name.key: "Fictional Candidate"}
    _fill_field(page, field, values[name.key], False)
    browser._check_populated(page, step, values)
    page.locator("#filters").evaluate("form => form.hidden = false")
    with pytest.raises(PortalBrowserError, match="before review") as error:
        browser._check_populated(page, step, values)
    assert "Fictional Candidate" not in str(error.value)
    assert URL not in str(error.value)
    with pytest.raises(PortalBrowserError, match="before fill"):
        browser._check_form(page, step)


@pytest.mark.parametrize(
    "extra_control",
    [
        '<input form="auxiliary" name="search">',
        '<input name="unowned">',
        '<button form="auxiliary" type="submit">Submit application</button>',
        '<button form="auxiliary" type="button">Open search</button>',
        '<button type="submit">Submit application</button>',
    ],
)
def test_competing_or_unowned_controls_keep_form_ambiguous(
    application_with_inactive_forms, extra_control
):
    page = application_with_inactive_forms
    page.evaluate("html => document.body.insertAdjacentHTML('beforeend', html)", extra_control)
    try:
        captured = _descriptor(page)
    except PortalBrowserError:
        return
    assert captured.form_count > 1


@pytest.mark.parametrize("change_during_review", [False, True])
def test_reviewed_upload_moves_submit_and_rechecks_before_click(
    chromium_page, tmp_path, monkeypatch, change_during_review
):
    """A Replace button takes the old Submit selector after attaching the PDF."""
    from playwright import sync_api

    html = """
        <form method="post" onsubmit="event.preventDefault(); document.querySelector('#done').hidden=false">
          <label>Resume <input name="resume" type="file" required></label>
          <button type="submit">Submit application</button>
        </form>
        <p id="done" hidden>Fictional employer received application</p>
        <script>
          document.querySelector('input').onchange = () => {
            const replace = document.createElement('button');
            replace.type = 'button';
            replace.textContent = 'Replace';
            document.querySelector('button').before(replace);
          };
          document.addEventListener('click', event => console.log(event.target.textContent));
        </script>
    """
    context = chromium_page.context
    context.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html))
    chromium_page.goto(URL)
    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"Fictional PDF for the attachment fixture")
    before = _descriptor(chromium_page)
    chromium_page.locator("input").set_input_files(resume)
    after = _descriptor(chromium_page)
    replace, moved_submit = after.actions
    assert before.fields == after.fields
    assert replace.selector == before.actions[0].selector != moved_submit.selector
    field = PlannedField(
        **before.fields[0].model_dump(),
        source=Source(
            kind="file", path=str(resume), sha256=hashlib.sha256(resume.read_bytes()).hexdigest()
        ),
    )
    step = StepPlan(
        url=URL,
        form_sha256=descriptor_digest(before),
        fields=[field],
        action_selector=before.actions[0].selector,
        action=before.actions[0],
        after_upload={"form_sha256": descriptor_digest(after), "action": moved_submit},
        wait=Wait(
            confirmation=Confirmation(
                selector="#done", text_contains="Fictional employer received application"
            )
        ),
    )
    plan = PortalPlan(
        job_id="fictional-upload",
        package_version=1,
        package_sha256="1" * 64,
        export_directory=str(tmp_path),
        allowed_urls=[URL],
        allowed_origins=["https://example.org"],
        steps=[step],
    )
    values = {0: {field.key: str(resume)}}
    reservation = {
        "attempt_id": "fictional",
        "values": values,
        "review": build_review(plan, values),
    }
    # Reuse the sandboxed fixture browser. execute opens its own fresh page.
    monkeypatch.setattr(sync_api, "sync_playwright", nullcontext)
    monkeypatch.setattr(browser, "_launch", lambda *_: (context, context.browser))
    monkeypatch.setattr(browser, "reserve_submission", lambda *_: reservation)
    monkeypatch.setattr(browser, "verify_reservation", lambda *_: None)
    monkeypatch.setattr(browser, "finish_submission", lambda *args, **kwargs: None)
    clicks = []
    context.on("console", lambda message: clicks.append(message.text))
    reviews = []

    def approve(event):
        reviews.append(event)
        if change_during_review:
            context.pages[-1].locator("form").evaluate("form => form.action='/other-job'")
        return True

    store = Store(tmp_path / "state")

    def submit():
        return execute(
            store,
            plan,
            "plan",
            "review",
            "Fictional approval",
            str(store.root / "browser-profiles" / "fictional"),
            before_action=approve,
            timeout=3000,
            url_validator=pinned_target,
        )

    if change_during_review:
        with pytest.raises(PortalBrowserError, match="after confirmation") as caught:
            submit()
        assert caught.value.code == "form_changed"
        assert clicks == []
    else:
        assert submit()["state"] == "acknowledgement_observed"
        assert clicks == ["Submit application"]
    assert len(reviews) == 1
