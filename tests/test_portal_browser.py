"""Fictional browser-adapter tests; no employer site or real credential is used."""

import hashlib
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

import careerkit.portal_browser as browser
import careerkit.portal_cli as portal_cli
from careerkit.portal import (
    Confirmation,
    FormAction,
    FormDescriptor,
    FormField,
    Option,
    PlannedField,
    PortalPlan,
    Source,
    StepPlan,
    Wait,
    build_review,
    descriptor_digest,
    origin,
)
from careerkit.portal_browser import (
    PortalBrowserError,
    _fill_field,
    _launch,
    _router,
    capture,
    execute,
)
from careerkit.security import Target
from careerkit.storage import Store

URL = "https://example.org/jobs/one/apply"
SECOND_URL = "https://example.org/jobs/one/details"
SECRET = "s3cr3t-fictional-runtime-value"


@pytest.fixture(autouse=True)
def playwright_stub(monkeypatch):
    package = ModuleType("playwright")
    package.__path__ = []
    sync_api = ModuleType("playwright.sync_api")
    sync_api.sync_playwright = None
    sync_api.TimeoutError = TimeoutError
    package.sync_api = sync_api
    monkeypatch.setitem(sys.modules, "playwright", package)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", sync_api)


class FakeLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector
        self.state = page.controls[selector]

    def count(self):
        return self.state["count"]

    def is_visible(self):
        return self.state["visible"]

    def is_enabled(self):
        return self.state["enabled"]

    def click(self, timeout=None):
        self.page.calls.append(("click", self.selector))
        if self.page.on_click:
            self.page.on_click(self.selector)
        else:
            self.page.controls["#confirmation"]["visible"] = True

    def fill(self, value):
        self.page.calls.append(("fill", self.selector, value))
        if self.state["kind"].startswith("select"):
            raise RuntimeError("fill is not valid for a select control")
        self.state["value"] = value

    def input_value(self):
        return self.state["value"]

    def set_checked(self, value):
        self.page.calls.append(("set_checked", self.selector, value))
        self.state["checked"] = value

    def is_checked(self):
        return self.state["checked"]

    def check(self):
        self.page.calls.append(("check", self.selector))
        group = self.state["group"]
        if group:
            for other in self.page.controls.values():
                if other["group"] == group:
                    other["checked"] = False
        self.state["checked"] = True

    def select_option(self, value):
        self.page.calls.append(("select_option", self.selector, value))
        if value not in self.state["options"]:
            raise RuntimeError("option is not available")
        self.state["value"] = value

    def set_input_files(self, value):
        self.page.calls.append(("set_input_files", self.selector, value))
        path = Path(value)
        if not path.is_file():
            raise RuntimeError("file does not exist")
        self.state["files"] = [path.name]

    def evaluate_all(self, script):
        return [list(self.state["files"])] if self.state["count"] else []

    def evaluate(self, script):
        return self.state.get("valid", True)

    def wait_for(self, state=None, timeout=None):
        self.page.calls.append(("wait_for", self.selector, state))
        if not self.state["visible"]:
            raise RuntimeError("element is not visible")

    def inner_text(self, timeout=None):
        return self.state["text"]


class FakePage:
    def __init__(self):
        self.url = "about:blank"
        self.controls = {}
        self.calls = []
        self.on_click = None
        self.goto_error = None

    def control(self, selector, **changes):
        state = {
            "count": 1,
            "visible": True,
            "enabled": True,
            "kind": "text",
            "value": "",
            "checked": False,
            "files": [],
            "text": "",
            "options": [],
            "group": None,
        }
        state.update(changes)
        if state["kind"] == "confirmation" and "visible" not in changes:
            state["visible"] = False
        self.controls[selector] = state
        return state

    def locator(self, selector):
        if selector not in self.controls:
            self.control(selector, count=0, visible=False, enabled=False)
        return FakeLocator(self, selector)

    def goto(self, url, wait_until=None, timeout=None):
        self.calls.append(("goto", url))
        if self.goto_error:
            raise self.goto_error
        self.url = url

    def wait_for_url(self, predicate, timeout=None):
        self.calls.append(("wait_for_url", self.url))
        if not predicate(self.url):
            raise RuntimeError("URL predicate did not match")

    def wait_for_function(self, predicate, timeout=None):
        assert timeout <= 4000


class FakeContext:
    def __init__(self, page):
        self.page = page
        self.closed = False

    @property
    def browser(self):
        return self

    def new_context(self, **kwargs):
        self.new_context_kwargs = kwargs
        return FakeContext(FakePage())

    def new_page(self):
        return self.page

    def route(self, pattern, handler):
        self.route_pattern = pattern
        self.route_handler = handler

    def close(self):
        self.closed = True


def install_context(monkeypatch, context):
    class Manager:
        def __enter__(self):
            return SimpleNamespace()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("playwright.sync_api.sync_playwright", lambda: Manager())
    monkeypatch.setattr(browser, "_launch", lambda *args, **kwargs: (context, context))


def field(key, label, kind, selector, source, *, options=None, option_value=None):
    return PlannedField(
        key=key,
        label=label,
        type=kind,
        required=True,
        selector=selector,
        options=options or [],
        option_value=option_value,
        source=source,
    )


def candidate(value):
    return Source(
        kind="candidate",
        value=value,
        note="Fictional candidate approved this value",
        approved=True,
    )


def make_step(url, fields, wait=None):
    descriptor = FormDescriptor(
        url=url,
        form_count=1,
        fields=[FormField(**item.model_dump(exclude={"source"})) for item in fields],
        actions=[FormAction(selector="#submit", label="Submit application", type="submit")],
    )
    step = StepPlan(
        url=url,
        form_sha256=descriptor_digest(descriptor),
        fields=fields,
        action_selector="#submit",
        wait=wait
        or Wait(
            confirmation=Confirmation(
                selector="#confirmation", text_contains="Employer received application"
            )
        ),
    )
    return step, descriptor


def make_plan(tmp_path, steps):
    urls = list(dict.fromkeys(step.url for step in steps))
    return PortalPlan(
        job_id="fictional-job",
        package_version=1,
        package_sha256="1" * 64,
        export_directory=str(tmp_path / "export"),
        allowed_urls=urls,
        allowed_origins=list(dict.fromkeys(origin(url) for url in urls)),
        steps=steps,
    )


def fake_ledger(monkeypatch, plan, values):
    finishes = []

    def reserve(*args):
        return {
            "attempt_id": "fictional-attempt",
            "values": values,
            "review": build_review(plan, values),
            "context": {},
        }

    def finish(store, plan, attempt_id, state, **kwargs):
        finishes.append({"attempt_id": attempt_id, "state": state, **kwargs})
        return finishes[-1]

    monkeypatch.setattr(browser, "reserve_submission", reserve)
    monkeypatch.setattr(browser, "verify_reservation", lambda *args: None)
    monkeypatch.setattr(browser, "finish_submission", finish)
    return finishes


def profile_dir(store):
    return str(store.root / "browser-profiles" / "dedicated")


def test_capture_sanitizes_unexpected_browser_errors(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")

    def broken_playwright():
        raise RuntimeError(f"failed at {URL}?token={SECRET} for fictional@example.invalid")

    monkeypatch.setattr("playwright.sync_api.sync_playwright", broken_playwright)
    with pytest.raises(PortalBrowserError) as caught:
        capture(
            store,
            profile_dir(store),
            URL,
            [URL],
            ["https://example.org"],
            url_validator=lambda _: None,
        )
    assert caught.value.code == "capture_failed"
    assert SECRET not in str(caught.value)
    assert "fictional@example.invalid" not in str(caught.value)
    assert "no form was filled or submitted" in str(caught.value)


def test_capture_does_not_fill_or_click(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    page = FakePage()
    context = FakeContext(page)
    install_context(monkeypatch, context)
    descriptor = FormDescriptor(url=URL, form_count=0, fields=[], actions=[])
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)
    captured = capture(
        store,
        profile_dir(store),
        URL,
        [URL],
        ["https://example.org"],
        url_validator=lambda _: None,
    )
    assert captured == descriptor
    assert [call[0] for call in page.calls] == ["goto"]
    assert context.closed


def test_router_allows_only_exact_navigation_and_approved_subresource_origins():
    handler = _router([URL], ["https://example.org"], lambda _: None)

    class Request:
        def __init__(self, url, navigation):
            self.url = url
            self.navigation = navigation

        def is_navigation_request(self):
            return self.navigation

    class Route:
        def __init__(self, url, navigation):
            self.request = Request(url, navigation)
            self.aborted = False
            self.continued = False

        def abort(self):
            self.aborted = True

        def continue_(self):
            self.continued = True

    allowed = Route(URL + "#form", True)
    handler(allowed)
    assert allowed.continued and not allowed.aborted
    redirect = Route("https://other.example/identity", True)
    handler(redirect)
    assert redirect.aborted and not redirect.continued
    subresource = Route("https://other.example/tracker.js", False)
    handler(subresource)
    assert subresource.aborted and not subresource.continued
    credential = Route("https://user:pass@example.org/form", True)
    handler(credential)
    assert credential.aborted and not credential.continued
    blank = Route("about:blank", False)
    handler(blank)
    assert blank.continued and not blank.aborted


def test_launch_pins_allowed_origins_and_disables_proxy(tmp_path):
    captured = {}

    class Chromium:
        def launch_persistent_context(self, **kwargs):
            captured.update(kwargs)
            return FakeContext(FakePage())

    def validator(url):
        return Target(url=url, host="example.org", address="93.184.216.34", path="/")

    context, persistent = _launch(
        SimpleNamespace(chromium=Chromium()),
        tmp_path / "profile",
        [URL],
        ["https://example.org"],
        False,
        validator,
    )
    assert captured["args"] == [
        "--no-proxy-server",
        "--host-resolver-rules=MAP example.org 93.184.216.34",
    ]
    assert captured["chromium_sandbox"] is True
    assert captured["accept_downloads"] is False
    assert captured["service_workers"] == "block"
    assert persistent.new_context_kwargs == {
        "accept_downloads": False,
        "service_workers": "block",
    }
    assert context.route_pattern == "**/*"
    with pytest.raises(ValueError, match="same host"):
        _launch(
            SimpleNamespace(chromium=Chromium()),
            tmp_path / "profile",
            [URL],
            ["https://example.org"],
            False,
            lambda _: None,
        )


def test_select_one_uses_select_option_not_text_fill():
    page = FakePage()
    page.control("#level", kind="select-one", options=["junior", "senior"])
    select = FormField(
        key="level",
        label="Level",
        type="select-one",
        required=True,
        selector="#level",
        options=[],
    )
    _fill_field(page, select, "junior", False)
    assert page.controls["#level"]["value"] == "junior"
    assert ("select_option", "#level", "junior") in page.calls
    assert not any(call[0] == "fill" for call in page.calls)


def test_execute_redacts_secret_verifies_upload_and_observes_acknowledgement(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    resume = tmp_path / "resume.pdf"
    resume.write_bytes(b"fictional resume")
    resume_sha = hashlib.sha256(resume.read_bytes()).hexdigest()
    fields = [
        field("email", "Email", "email", "#email", candidate("fictional@example.invalid")),
        field(
            "password", "Password", "password", "#password", Source(kind="secret", prompt="Hidden")
        ),
        field(
            "resume",
            "Resume",
            "file",
            "#resume",
            Source(kind="file", path=str(resume), sha256=resume_sha),
        ),
        field(
            "authorization",
            "Work authorization confirmed",
            "checkbox",
            "#authorization",
            candidate("true"),
        ),
        field(
            "level",
            "Level",
            "select-one",
            "#level",
            candidate("junior"),
            options=[
                Option(value="junior", label="Junior"),
                Option(value="senior", label="Senior"),
            ],
        ),
    ]
    step, descriptor = make_step(URL, fields)
    plan = make_plan(tmp_path, [step])
    values = {
        0: {
            "email": "fictional@example.invalid",
            "password": None,
            "resume": str(resume),
            "authorization": "true",
            "level": "junior",
        }
    }
    finishes = fake_ledger(monkeypatch, plan, values)
    page = FakePage()
    page.control("#email")
    page.control("#password")
    page.control("#resume", kind="file")
    page.control("#authorization", kind="checkbox")
    page.control("#level", kind="select-one", options=["junior", "senior"])
    page.control("#submit", kind="action")
    page.control(
        "#confirmation",
        kind="confirmation",
        text="Employer received application FICT-123. Keep this confirmation.",
    )
    context = FakeContext(page)
    install_context(monkeypatch, context)
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)
    reviews = []

    def review_and_approve(event):
        reviews.append(event)
        return True

    result = execute(
        store,
        plan,
        "plan-sha",
        "review-sha",
        "Fictional attempt approval",
        profile_dir(store),
        secret_reader=lambda prompt: SECRET,
        before_action=review_and_approve,
        url_validator=lambda _: None,
    )
    assert result["state"] == "acknowledgement_observed"
    assert finishes[0]["state"] == "acknowledgement_observed"
    assert page.controls["#authorization"]["checked"] is True
    assert page.controls["#resume"]["files"] == ["resume.pdf"]
    assert page.controls["#level"]["value"] == "junior"
    assert reviews[0]["review"]["steps"][0]["fields"][1]["value"] == "[hidden runtime input]"
    serialized = json.dumps(result) + json.dumps(reviews) + json.dumps(finishes)
    assert SECRET not in serialized
    confirmation = Path(result["confirmation_path"]).read_text()
    assert "Employer received application FICT-123" in confirmation
    assert SECRET not in confirmation
    assert context.closed


def test_form_change_aborts_before_secret_fill_or_action(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    fields = [
        field(
            "password", "Password", "password", "#password", Source(kind="secret", prompt="Hidden")
        )
    ]
    step, descriptor = make_step(URL, fields)
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {"password": None}})
    page = FakePage()
    page.control("#password")
    page.control("#submit", kind="action")
    context = FakeContext(page)
    install_context(monkeypatch, context)
    changed = descriptor.model_copy(deep=True)
    changed.fields[0].label = "Changed label"
    monkeypatch.setattr(browser, "_descriptor", lambda current: changed)
    prompts = []
    with pytest.raises(PortalBrowserError) as caught:
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional attempt approval",
            profile_dir(store),
            secret_reader=lambda prompt: prompts.append(prompt) or SECRET,
            before_action=lambda event: True,
            url_validator=lambda _: None,
        )
    assert caught.value.code == "form_changed"
    assert prompts == []
    assert not any(call[0] in {"fill", "click"} for call in page.calls)
    assert finishes == [
        {"attempt_id": "fictional-attempt", "state": "uncertain", "reason_code": "form_changed"}
    ]


def test_captcha_stops_before_fill_or_action(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    step, descriptor = make_step(URL, [])
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {}})
    page = FakePage()
    page.control("#submit", kind="action")
    context = FakeContext(page)
    install_context(monkeypatch, context)
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)

    def captcha(current):
        raise PortalBrowserError("captcha_required", "Fictional CAPTCHA stop")

    monkeypatch.setattr(browser, "_reject_captcha", captcha)
    with pytest.raises(PortalBrowserError) as caught:
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional attempt approval",
            profile_dir(store),
            before_action=lambda event: True,
            url_validator=lambda _: None,
        )
    assert caught.value.code == "captcha_required"
    assert not any(call[0] in {"fill", "click"} for call in page.calls)
    assert finishes[0]["reason_code"] == "captcha_required"


def test_unexpected_browser_error_is_sanitized_and_closed(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    step, descriptor = make_step(URL, [])
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {}})
    page = FakePage()
    page.goto_error = RuntimeError(f"raw browser error containing {SECRET}")
    context = FakeContext(page)
    install_context(monkeypatch, context)
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)
    with pytest.raises(PortalBrowserError) as caught:
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional attempt approval",
            profile_dir(store),
            before_action=lambda event: True,
            url_validator=lambda _: None,
        )
    assert caught.value.code == "browser_error"
    assert SECRET not in str(caught.value)
    assert finishes[0]["state"] == "uncertain"
    assert finishes[0]["reason_code"] == "browser_error"


def test_multi_step_wait_requires_the_exact_approved_url(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    first, first_descriptor = make_step(URL, [], Wait(url=SECOND_URL))
    second, second_descriptor = make_step(SECOND_URL, [])
    plan = make_plan(tmp_path, [first, second])
    fake_ledger(monkeypatch, plan, {0: {}, 1: {}})
    page = FakePage()
    page.control("#submit", kind="action")
    page.control(
        "#confirmation",
        kind="confirmation",
        text="Employer received application FICT-MULTI",
    )

    def clicked(selector):
        if len([call for call in page.calls if call[0] == "click"]) == 1:
            page.url = SECOND_URL
        else:
            page.controls["#confirmation"]["visible"] = True

    page.on_click = clicked
    context = FakeContext(page)
    install_context(monkeypatch, context)
    descriptors = {URL: first_descriptor, SECOND_URL: second_descriptor}
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptors[current.url])
    result = execute(
        store,
        plan,
        "plan-sha",
        "review-sha",
        "Fictional attempt approval",
        profile_dir(store),
        before_action=lambda event: True,
        url_validator=lambda _: None,
    )
    assert result["state"] == "acknowledgement_observed"
    assert ("wait_for_url", SECOND_URL) in page.calls
    assert len([call for call in page.calls if call[0] == "click"]) == 2


def test_declined_final_confirmation_cancels_without_click(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    step, descriptor = make_step(URL, [])
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {}})
    page = FakePage()
    page.control("#submit", kind="action")
    context = FakeContext(page)
    install_context(monkeypatch, context)
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)

    def decline(event):
        raise PortalBrowserError("confirmation_declined", "Fictional candidate declined")

    with pytest.raises(PortalBrowserError) as caught:
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional attempt approval",
            profile_dir(store),
            before_action=decline,
            url_validator=lambda _: None,
        )
    assert caught.value.code == "confirmation_declined"
    assert not any(call[0] == "click" for call in page.calls)
    assert finishes[0]["state"] == "cancelled"
    assert finishes[0]["reason_code"] == "confirmation_declined"


def test_visible_observation_never_claims_a_receipt(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    step, descriptor = make_step(URL, [], Wait(observe_seconds=15))
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {}})
    page = FakePage()
    page.control("#submit", kind="action")
    page.on_click = lambda selector: None
    waits = []
    page.wait_for_timeout = waits.append
    install_context(monkeypatch, FakeContext(page))
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)
    result = execute(
        store,
        plan,
        "plan-sha",
        "review-sha",
        "Fictional attempt approval",
        profile_dir(store),
        before_action=lambda event: True,
        url_validator=lambda _: None,
        headed=True,
    )
    assert waits == [15000] and page.calls.count(("click", "#submit")) == 1
    assert finishes == [result]
    assert result["state"] == "uncertain" and result["reason_code"] == "candidate_observation"


def test_cli_requires_distinct_confirmation_after_populated_review(monkeypatch):
    plan = SimpleNamespace(steps=[object()])
    event = {"step_index": 0, "review": {"fields": ["fictional populated review"]}}
    output = []
    monkeypatch.setattr(portal_cli, "_output", output.append)
    monkeypatch.setattr(portal_cli.typer, "confirm", lambda *args, **kwargs: False)
    with pytest.raises(PortalBrowserError) as caught:
        portal_cli._confirm_populated_action(plan, event)
    assert caught.value.code == "confirmation_declined"
    assert output == [{"pre_submit_review": event}]


@pytest.mark.parametrize("change", ["value", "validity", "label", "challenge"])
def test_recheck_after_review_detects_changes_before_click(tmp_path, monkeypatch, change):
    store = Store(tmp_path / "state")
    fields = [field("name", "Name", "text", "#name", candidate("Fictional"))]
    step, descriptor = make_step(URL, fields)
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {"name": "Fictional"}})
    page = FakePage()
    page.control("#submit", kind="action")
    name = page.control("#name")
    install_context(monkeypatch, FakeContext(page))
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)

    def change_during_review(event):
        if change == "value":
            name["value"] = "Unexpected value"
        elif change == "validity":
            name["valid"] = False
        elif change == "label":
            descriptor.fields[0].label = "Different name"
        else:
            monkeypatch.setattr(browser, "_reject_captcha", lambda page: reject())
        return True

    def reject():
        raise PortalBrowserError("captcha_required", "Fictional challenge")

    with pytest.raises(PortalBrowserError) as caught:
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional approval",
            profile_dir(store),
            before_action=change_during_review,
            url_validator=lambda _: None,
        )
    assert (
        caught.value.code
        == {
            "value": "value_mismatch",
            "validity": "field_invalid",
            "label": "form_changed",
            "challenge": "captcha_required",
        }[change]
    )
    assert finishes[0]["state"] == "uncertain"
    assert not any(call[0] == "click" for call in page.calls)


def test_preexisting_confirmation_cannot_pass_as_new_acknowledgement(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    step, descriptor = make_step(URL, [])
    plan = make_plan(tmp_path, [step])
    fake_ledger(monkeypatch, plan, {0: {}})
    page = FakePage()
    page.control("#submit", kind="action")
    page.control(
        "#confirmation", kind="confirmation", visible=True, text="Employer received application"
    )
    install_context(monkeypatch, FakeContext(page))
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)
    with pytest.raises(PortalBrowserError) as caught:
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional approval",
            profile_dir(store),
            before_action=lambda event: True,
            url_validator=lambda _: None,
        )
    assert caught.value.code == "stale_confirmation"
    assert not any(call[0] == "click" for call in page.calls)


def test_optional_blank_mapping_never_sends_unreviewed_defaults():
    page = FakePage()
    page.control("#file", kind="file")
    item = FormField(key="file", label="Extra file", selector="#file", type="file")
    _fill_field(page, item, None, False)
    assert not page.calls
    page.controls["#file"]["files"] = ["unexpected.pdf"]
    with pytest.raises(PortalBrowserError, match="Value changed"):
        _fill_field(page, item, None, False)


def test_private_profile_and_output_refuse_parent_traversal(tmp_path):
    store = Store(tmp_path / "state")
    with pytest.raises(ValueError, match="dedicated profile"):
        browser._profile_directory(store, str(store.root / "browser-profiles/../../escape"))
    with pytest.raises(ValueError, match="private"):
        portal_cli._output_path(store, Path("../../escape"), "portal-plans")


def test_execute_requires_a_final_confirmation_callback(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    step, descriptor = make_step(URL, [])
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {}})
    page = FakePage()
    page.control("#submit", kind="action")
    page.control(
        "#confirmation", kind="confirmation", text="Employer received application FICT-123"
    )
    install_context(monkeypatch, FakeContext(page))
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)
    with pytest.raises(ValueError, match="confirmation callback"):
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional attempt approval",
            profile_dir(store),
            url_validator=lambda _: None,
        )
    assert finishes == []
    assert not any(call[0] == "click" for call in page.calls)


def test_final_confirmation_must_return_explicit_approval(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    step, descriptor = make_step(URL, [])
    plan = make_plan(tmp_path, [step])
    finishes = fake_ledger(monkeypatch, plan, {0: {}})
    page = FakePage()
    page.control("#submit", kind="action")
    page.control(
        "#confirmation", kind="confirmation", text="Employer received application FICT-123"
    )
    install_context(monkeypatch, FakeContext(page))
    monkeypatch.setattr(browser, "_descriptor", lambda current: descriptor)
    with pytest.raises(PortalBrowserError) as caught:
        execute(
            store,
            plan,
            "plan-sha",
            "review-sha",
            "Fictional attempt approval",
            profile_dir(store),
            before_action=lambda event: None,
            url_validator=lambda _: None,
        )
    assert caught.value.code == "confirmation_declined"
    assert not any(call[0] == "click" for call in page.calls)
    assert finishes[0]["state"] == "cancelled"
