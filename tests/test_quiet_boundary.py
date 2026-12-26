"""Transport and native form checks for isolated, fictional application boards."""

import os
import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from careerkit import portal_browser as browser
from careerkit.portal_browser import PortalBrowserError
from careerkit.security import Target

URL = "https://fictional.example.invalid/jobs/one/apply"
MULTIPART = "multipart/form-data; boundary=fictional"


@pytest.mark.parametrize(("sent", "state"), [(False, "cancelled"), (True, "uncertain")])
def test_boundary_failure_only_releases_capacity_before_dispatch(monkeypatch, sent, state):
    plan = SimpleNamespace(
        permit_sha256="1" * 64,
        steps=[
            SimpleNamespace(
                url=URL,
                fields=[],
                wait=SimpleNamespace(observe_seconds=None),
                populated_selector="#submit",
                populated_sha256="hash",
            )
        ],
        allowed_urls=[URL],
        allowed_origins=["https://fictional.example.invalid"],
    )
    monkeypatch.setitem(
        sys.modules, "playwright.sync_api", SimpleNamespace(sync_playwright=nullcontext)
    )
    monkeypatch.setattr(browser, "_profile_directory", Mock())
    reservation = {
        "attempt_id": "test",
        "review": {},
        "values": {0: {}},
        "context": {"job": SimpleNamespace(title="Fictional Developer")},
    }
    monkeypatch.setattr(browser, "reserve_submission", Mock(return_value=reservation))
    for check in ("_check_form", "_check_native_form", "_check_populated", "verify_reservation"):
        monkeypatch.setattr(browser, check, Mock())
    finish = Mock()
    monkeypatch.setattr(browser, "finish_submission", finish)
    context = Mock()
    context.new_page.return_value.locator.return_value.click.side_effect = TimeoutError()
    monkeypatch.setattr(browser, "_launch", Mock(return_value=(context, Mock())))
    monkeypatch.setattr(browser, "_NativeBoundary", Mock(return_value=Mock(sent=sent)))
    with pytest.raises(PortalBrowserError):
        browser.execute(
            Mock(),
            plan,
            "plan",
            "review",
            "note",
            "profile",
            before_action=Mock(return_value=True),
            url_validator=lambda url: None,
        )
    context.new_page.return_value.locator.return_value.click.assert_called_once()
    assert finish.call_args.args[3] == state


def test_boundary_limits_requests_to_one_get_and_one_armed_post():
    page = Mock()
    gate = browser._NativeBoundary(page, URL)
    recheck = Mock()
    handler = page.context.route.call_args.args[1]

    def request(method="GET", url=URL, *, navigation=True, content_type=MULTIPART, **changes):
        route = Mock()
        details = dict(
            url=url,
            method=method,
            is_navigation_request=lambda: navigation,
            frame=page.main_frame,
            redirected_from=None,
            header_value=lambda key: content_type,
        )
        route.request = SimpleNamespace(**{**details, **changes})
        handler(route)
        assert route.abort.called != route.fallback.called
        return route.fallback.called

    with pytest.raises(PortalBrowserError):
        gate.arm(recheck)
    assert not request("POST")
    assert not request(url=URL + "/other")
    assert not request(navigation=False)
    assert not request(frame=object())
    assert not request(redirected_from=object())
    assert request()
    assert not request()
    assert not request("POST")
    gate.arm(recheck)
    assert not request("POST", url=URL + "/other")
    assert not request("POST", navigation=False)
    assert not request("POST", content_type="application/json")
    assert not request("POST", frame=object())
    assert not request("POST", redirected_from=object())
    recheck.assert_not_called()
    assert request("POST")
    recheck.assert_called_once_with()
    assert gate.sent
    assert not request("POST")
    with pytest.raises(PortalBrowserError):
        gate.arm(recheck)


def test_revocation_while_waiting_for_click_stops_the_post():
    page = Mock()
    gate = browser._NativeBoundary(page, URL)
    route = Mock()
    route.request = Mock(url=URL, method="GET", frame=page.main_frame, redirected_from=None)
    gate._route(route)
    route.fallback.assert_called_once()
    gate.arm(Mock(side_effect=ValueError("Fictional revoked permit")))
    route.request.method = "POST"
    route.request.header_value.return_value = MULTIPART
    gate._route(route)
    route.abort.assert_called_once()
    route.fallback.assert_called_once()
    assert not gate.sent
    with pytest.raises(PortalBrowserError):
        gate.arm(Mock())


@pytest.mark.parametrize("status", [301, 302, 307, 308, 401, 403, 429, 500])
def test_chromium_blocks_redirects_and_error_responses(status):
    gate = browser._NativeBoundary(Mock(), URL)
    handler = gate.session.on.call_args.args[1]
    handler({"requestId": "fictional-request", "responseStatusCode": status})
    gate.session.send.assert_called_with(
        "Fetch.failRequest", {"requestId": "fictional-request", "errorReason": "BlockedByClient"}
    )


@pytest.mark.skipif(
    os.environ.get("CAREERKIT_TEST_CHROMIUM") != "1", reason="requires sandboxed Chromium"
)
def test_disabled_scripts_and_native_control_ownership(tmp_path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    calls = []
    form = """
        <h1>Fictional Developer</h1>
        <form id="apply" method="post" enctype="multipart/form-data">
          <label>Name <input name="name" required></label>
          <label>Email <input type="email" name="email" required></label>
          <label>Resume <input type="file" name="resume" required></label>
          <button type="submit">Submit application</button>
        </form>
        <script>document.body.innerText = 'Page scripts must be disabled'</script>
        <img src="/tracking-image">
    """

    def intercept(route):
        calls.append((route.request.method, route.request.url))
        route.fulfill(content_type="text/html", body=form)

    monkeypatch.setattr(browser, "_router", lambda *_: intercept)
    with playwright.sync_playwright() as runtime:
        context, persistent = browser._launch(
            runtime,
            tmp_path / "fictional",
            [URL],
            ["https://fictional.example.invalid"],
            False,
            lambda url: Target(url, "fictional.example.invalid", "192.0.2.1", "/"),
            delegated=True,
        )
        try:
            page = context.new_page()
            browser._NativeBoundary(page, URL)
            page.goto(URL)
            assert calls == [("GET", URL)]
            assert len(browser._descriptor(page).fields) == 3
            browser._check_native_form(page, 3, "Fictional Developer")
            with pytest.raises(PortalBrowserError, match="exact role"):
                browser._check_native_form(page, 3, "Senior Fictional Developer")
            page.locator("form").evaluate(
                "el => el.insertAdjacentHTML('beforeend','<p>By submitting you agree to retention.</p>')"
            )
            with pytest.raises(PortalBrowserError, match="terms"):
                browser._check_native_form(page, 3, "Fictional Developer")
            page.locator("form p").evaluate("el => el.remove()")
            for change in (
                '<input type="hidden" name="other" value="yes">',
                '<input name="other" style="display:none">',
                '<input type="checkbox" name="consent" checked>',
                '<input name="other" form="apply">',
                '<button type="submit">Save</button>',
            ):
                page.locator("form").evaluate(
                    "(form, html) => form.insertAdjacentHTML('beforeend', html)", change
                )
                with pytest.raises(PortalBrowserError, match="native|multipart"):
                    browser._check_native_form(page, len(browser._descriptor(page).fields))
                page.locator("form").evaluate("form => form.lastElementChild.remove()")
            for selector, attr, value in (
                ("form", "enctype", "application/x-www-form-urlencoded"),
                ("form", "action", "/other"),
                ("button", "formaction", "/other"),
                ("button", "name", "extra"),
                ("input[type=email]", "name", "name"),
                ("input[type=file]", "form", "unrelated"),
            ):
                page.locator(selector).evaluate(
                    "(el, pair) => el.setAttribute(...pair)", [attr, value]
                )
                with pytest.raises(PortalBrowserError):
                    browser._check_native_form(page, 3)
                page.locator("body").evaluate("(body, html) => body.innerHTML = html", form)
                browser._descriptor(page)
                browser._check_native_form(page, 3)
            assert calls == [("GET", URL)]
        finally:
            context.close()
            persistent.close()
