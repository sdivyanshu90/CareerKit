"""Optional Playwright adapter for approval-bound portal plans.

Live forms are untrusted. Dedicated profiles, exact destination allowlists and
form hashes limit exposure; no credential or form value is written to logs.
"""

from __future__ import annotations

import getpass
import hashlib
import json
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urldefrag

from careerkit.models import now
from careerkit.portal import (
    FormDescriptor,
    PortalPlan,
    descriptor_digest,
    finish_submission,
    origin,
    reserve_submission,
    verify_reservation,
)
from careerkit.security import validate_url
from careerkit.storage import Store, private_dir, write_private


class PortalBrowserError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


_DESCRIPTOR_JS = r"""
() => {
  const compact = (value) => (value || '').replace(/\s+/g, ' ').trim().slice(0, 240);
  const visible = (el) => el.getClientRects().length > 0 &&
    !el.closest('[hidden],[aria-hidden="true"]');
  const referenced = (el, attr) => (el.getAttribute(attr) || '').split(/\s+/)
    .map(id => document.getElementById(id)?.textContent || '').join(' ').trim();
  const labelFor = (el) => {
    const labels = Array.from(el.labels || []).map(label => label.textContent).join(' ').trim();
    const group = el.closest('fieldset,[role="group"]');
    const legend = group?.querySelector('legend')?.textContent || '';
    return compact(el.getAttribute('aria-label') || referenced(el, 'aria-labelledby') ||
      (el.type === 'radio' ? legend : '') || labels || legend || el.placeholder || el.name || el.type);
  };
  const counts = {};
  const fields = [];
  const candidates = Array.from(document.querySelectorAll('input,select,textarea'));
  // A native drop zone may show only its associated label. Never discover an
  // arbitrary hidden input or treat a custom widget as a file control.
  const exposed = el => visible(el) || (el.type === 'file' && el.form &&
    !el.closest('[aria-hidden="true"]') &&
    Array.from(el.labels || []).some(label => label.control === el && visible(label) &&
      label.closest('form') === el.form && compact(label.innerText)));
  const buttons = Array.from(document.querySelectorAll('button,input[type="submit"],input[type="button"],[role="button"]'));
  let formCount = document.forms.length;
  let active = null;
  if (formCount > 1) {
    // Hidden newsletter/contact forms shouldn't disqualify an otherwise
    // unambiguous application. Respect the native owner, including form=.
    const controls = candidates.filter(el => el.type !== 'hidden' && exposed(el));
    const actions = buttons.filter(visible);
    const owner = controls[0]?.form;
    if (owner && controls.every(el => el.form === owner) &&
        actions.some(el => el.type === 'submit' && el.form === owner) &&
        actions.every(el => el.form === owner || (!el.form && el.type === 'button' && !el.hasAttribute('form')))) {
      active = owner;
      formCount = 1;
    }
  }
  candidates.forEach((el, index) => {
    const type = (el.type || el.tagName).toLowerCase();
    if (!exposed(el) || el.disabled || ['hidden','submit','button','reset','image'].includes(type)) return;
    el.setAttribute('data-ck-portal-field', String(index));
    const label = labelFor(el) || `${type}-${index}`;
    const base = label.toLowerCase() || `${type}-${index}`;
    counts[base] = (counts[base] || 0) + 1;
    const key = counts[base] === 1 ? base : `${base} #${counts[base]}`;
    let options = [];
    let optionValue = null;
    if (type.startsWith('select')) {
      options = Array.from(el.options).map(option => ({
        value: option.value,
        label: compact(option.textContent) || option.value,
      }));
    } else if (type === 'radio') {
      optionValue = el.value;
      const group = el.name ? Array.from(document.querySelectorAll(`input[type="radio"][name="${CSS.escape(el.name)}"]`)) : [el];
      options = group.map(input => ({
        value: input.value,
        label: labelFor(input) || input.value,
      }));
    }
    fields.push({
      key,
      label,
      name: el.name || null,
      type,
      required: el.required || el.getAttribute('aria-required') === 'true',
      selector: `[data-ck-portal-field="${index}"]`,
      option_value: optionValue,
      options,
      group: type === 'radio' ? (el.name || key) : null,
    });
  });
  const actions = [];
  // Named form elements (including hidden routing fields named "action")
  // can shadow the native properties. Bind the browser's resolved destination.
  const nativeForm = (form, key) =>
    Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, key).get.call(form);
  buttons.forEach((el, index) => {
    if (!visible(el) || (active && el.form !== active)) return;
    el.setAttribute('data-ck-portal-action', String(index));
    const form = el.type === 'submit' ? el.form : null;
    actions.push({
      selector: `[data-ck-portal-action="${index}"]`,
      label: compact(el.innerText || el.value || el.getAttribute('aria-label') || el.textContent) || `action-${index}`,
      type: (el.type || el.tagName).toLowerCase(),
      destination: form ? (el.hasAttribute('formaction') ? el.formAction : nativeForm(form, 'action')) : null,
      method: form ? (el.hasAttribute('formmethod') ? el.formMethod : nativeForm(form, 'method')) : null,
    });
  });
  return {
    schema_version: 1,
    url: location.href,
    form_count: formCount || (fields.length ? 1 : 0),
    fields,
    actions,
  };
}
"""


def _hidden_prompt(prompt: str) -> str:
    value = getpass.getpass(f"{prompt}: ")
    if not value:
        raise PortalBrowserError("secret_input_required", "Hidden runtime input is required")
    if len(value) > 4096:
        raise PortalBrowserError("secret_too_long", "Hidden runtime input is too long")
    return value


def _profile_directory(store: Store, path: str) -> Path:
    root = private_dir(store.root / "browser-profiles").absolute()
    selected = Path(path).expanduser().absolute()
    if ".." in selected.parts or selected == root or not selected.is_relative_to(root):
        raise ValueError("Use a dedicated profile under CareerKit's browser-profiles directory")
    marker = selected / ".careerkit-portal-profile.json"
    if selected.exists() and any(selected.iterdir()) and not marker.exists():
        raise ValueError("The dedicated browser profile is not initialized by CareerKit")
    private_dir(selected)
    if marker.is_symlink():
        raise ValueError("The dedicated browser profile marker must not be a symlink")
    if marker.exists():
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            raise ValueError("The dedicated browser profile marker is invalid") from None
        if data.get("purpose") != "dedicated-portal-automation":
            raise ValueError("The browser profile marker has the wrong purpose")
    else:
        if any(selected.iterdir()):
            raise ValueError("The dedicated browser profile is not empty")
        write_private(
            marker,
            json.dumps({"schema_version": 1, "purpose": "dedicated-portal-automation"}, indent=2),
            replace=False,
        )
    return selected


def _check_urls(allowed_urls: list[str], allowed_origins: list[str], validator) -> None:
    url_origins = set()
    for url in allowed_urls:
        validator(url)
        url_origins.add(origin(url))
    for item in allowed_origins:
        if origin(item + "/") != item:
            raise ValueError("Allowed origins must be normalized HTTPS origins")
        validator(item + "/")
    if not url_origins.issubset(set(allowed_origins)):
        raise ValueError("Every allowed URL origin must also be allowed")


def _router(allowed_urls: list[str], allowed_origins: list[str], validator):
    cache = set()

    def validate(url: str) -> None:
        if url not in cache:
            validator(url)
            origin(url)
            cache.add(url)

    def route_handler(route) -> None:
        request = route.request
        url = request.url
        try:
            if request.is_navigation_request():
                clean = urldefrag(url).url
                if clean not in allowed_urls:
                    route.abort()
                    return
                validate(clean)
            else:
                if url == "about:blank":
                    route.continue_()
                    return
                if origin(url) not in allowed_origins:
                    route.abort()
                    return
                validate(url)
            route.continue_()
        except Exception:
            route.abort()

    return route_handler


def _launch(
    playwright,
    profile: Path,
    allowed_urls: list[str],
    allowed_origins: list[str],
    headed: bool,
    validator,
):
    rules = []
    for item in allowed_origins:
        target = validator(item + "/")
        expected_host = origin(item + "/").removeprefix("https://")
        if target is None or target.host != expected_host:
            raise ValueError("Browser URL validation must return a target for the same host")
        address = f"[{target.address}]" if ":" in target.address else target.address
        rules.append(f"MAP {target.host} {address}")
    args = ["--no-proxy-server"]
    if rules:
        args.append(f"--host-resolver-rules={','.join(rules)}")
    persistent = playwright.chromium.launch_persistent_context(
        user_data_dir=str(profile),
        headless=not headed,
        chromium_sandbox=True,
        accept_downloads=False,
        service_workers="block",
        args=args,
    )
    instance = persistent.browser
    if instance is None:
        persistent.close()
        raise ValueError("The dedicated browser could not create an incognito context")
    try:
        context = instance.new_context(accept_downloads=False, service_workers="block")
    except Exception:
        persistent.close()
        raise
    context.route("**/*", _router(allowed_urls, allowed_origins, validator))
    return context, persistent


def _reject_captcha(page) -> None:
    challenge = page.locator(
        'iframe[src*="recaptcha"],iframe[src*="hcaptcha"],'
        'iframe[src*="challenges.cloudflare.com"],.g-recaptcha,.h-captcha,.cf-turnstile'
    )
    if challenge.count():
        raise PortalBrowserError(
            "captcha_required",
            "A CAPTCHA or human challenge requires manual completion; no bypass was attempted",
        )


def _descriptor(page) -> FormDescriptor:
    return FormDescriptor.model_validate(page.evaluate(_DESCRIPTOR_JS))


def _wait_for_form(page, timeout: int) -> None:
    """Give client-rendered boards a bounded window to attach their controls."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    _reject_captcha(page)
    try:
        page.wait_for_function(
            """() => {
                const visible = selector => Array.from(document.querySelectorAll(selector))
                    .some(el => el.getClientRects().length && !el.closest('[hidden],[aria-hidden="true"]'));
                return visible('input:not([type=hidden]),select,textarea') &&
                    visible('button,input[type=submit],input[type=button],[role=button]');
            }""",
            timeout=min(timeout, 4000),
        )
    except PlaywrightTimeout:
        # Preserve partial descriptors for inspection. Execution separately checks
        # the approved hash, including steps that only contain a review button.
        pass
    _reject_captcha(page)


def capture(
    store: Store,
    profile_dir: str,
    url: str,
    allowed_urls: list[str],
    allowed_origins: list[str],
    *,
    headed: bool = False,
    timeout: int = 30_000,
    url_validator=None,
) -> FormDescriptor:
    """Capture labels/selectors only; never read or print existing field values."""
    if url not in allowed_urls or origin(url) not in allowed_origins:
        raise ValueError("The capture URL and origin must be explicitly allowed")
    if not 1000 <= timeout <= 120_000:
        raise ValueError("Timeout must be between 1 and 120 seconds")
    url_validator = url_validator or validate_url
    _check_urls(allowed_urls, allowed_origins, url_validator)
    profile = _profile_directory(store, profile_dir)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise ValueError(
            "Install browser support with uv sync --extra browser and playwright install chromium"
        ) from None
    try:
        with sync_playwright() as playwright:
            context, persistent = _launch(
                playwright, profile, allowed_urls, allowed_origins, headed, url_validator
            )
            try:
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=timeout)
                _wait_for_form(page, timeout)
                descriptor = _descriptor(page)
                if descriptor.url not in allowed_urls:
                    raise PortalBrowserError(
                        "redirect_not_allowed", "The form redirected to an unapproved URL"
                    )
                return descriptor
            finally:
                try:
                    context.close()
                finally:
                    persistent.close()
    except PortalBrowserError:
        raise
    except Exception:
        raise PortalBrowserError(
            "capture_failed", "Portal capture failed; no form was filled or submitted"
        ) from None


def _fill_field(page, field, value: str | None, secret: bool) -> None:
    locator = page.locator(field.selector)
    if locator.count() != 1:
        raise PortalBrowserError("field_changed", f"Field count changed for {field.label}")
    if value is None and not field.required and not secret:
        # A blank mapping is deliberate. Never replace it with a portal default.
        _verify_value(locator, field, None)
        return
    if field.type == "file":
        if not value:
            raise PortalBrowserError("missing_value", f"No approved file for {field.label}")
        path = Path(value)
        if (
            path.is_symlink()
            or hashlib.sha256(path.read_bytes()).hexdigest() != field.source.sha256
        ):
            raise PortalBrowserError("attachment_mismatch", "The approved upload changed")
        locator.set_input_files(value)
        names = locator.evaluate_all(
            "els => els.map(el => Array.from(el.files || [], file => file.name))"
        )
        if names != [[Path(value).name]]:
            raise PortalBrowserError("attachment_mismatch", f"Attachment changed for {field.label}")
        return
    if field.type == "checkbox":
        if value not in {"true", "false"}:
            raise PortalBrowserError(
                "invalid_value", f"Checkbox value is invalid for {field.label}"
            )
        locator.set_checked(value == "true")
        if locator.is_checked() != (value == "true"):
            raise PortalBrowserError(
                "value_mismatch", f"Checkbox verification failed for {field.label}"
            )
        return
    if field.type == "radio":
        if value == field.option_value:
            locator.check()
            if not locator.is_checked():
                raise PortalBrowserError(
                    "value_mismatch", f"Radio verification failed for {field.label}"
                )
        return
    if field.type == "select-multiple":
        raise PortalBrowserError(
            "unsupported_field", f"Multi-select field requires manual completion: {field.label}"
        )
    if field.type in {"select", "select-one"}:
        locator.select_option(value or "")
        if locator.input_value() != (value or ""):
            raise PortalBrowserError(
                "value_mismatch", f"Select verification failed for {field.label}"
            )
        return
    if value is None:
        if field.required:
            raise PortalBrowserError(
                "missing_value", f"A required value is missing for {field.label}"
            )
        value = ""
    if field.required and not value:
        raise PortalBrowserError("missing_value", f"A required value is empty for {field.label}")
    locator.fill(value)
    if not secret and locator.input_value() != value:
        raise PortalBrowserError(
            "value_mismatch", f"Filled value verification failed for {field.label}"
        )


def _verify_value(locator, field, expected: str | None) -> None:
    if field.type == "file":
        names = locator.evaluate_all(
            "els => els.map(el => Array.from(el.files || [], file => file.name))"
        )
        matches = names == ([[Path(expected).name]] if expected else [[]])
    elif field.type == "checkbox":
        matches = locator.is_checked() == (expected == "true")
    elif field.type == "radio":
        matches = locator.is_checked() == (expected is not None and expected == field.option_value)
    else:
        matches = locator.input_value() == (expected or "")
    if not matches:
        raise PortalBrowserError("value_mismatch", f"Value changed for {field.label}")


def _check_form(page, step, *, populated: bool = False, confirmed: bool = False) -> None:
    _reject_captcha(page)
    descriptor = _descriptor(page)
    expected_hash = step.populated_sha256 if populated else step.form_sha256
    if descriptor.url != step.url or descriptor_digest(descriptor) != expected_hash:
        stage = (
            "after confirmation" if confirmed else "before review" if populated else "before fill"
        )
        # Report only structural information. Labels and URLs can contain applicant data.
        raise PortalBrowserError(
            "form_changed",
            f"The portal form or destination changed {stage} "
            f"(same URL: {descriptor.url == step.url}, forms: {descriptor.form_count}, "
            f"fields: {len(descriptor.fields)}, actions: {len(descriptor.actions)})",
        )


def _check_populated(
    page, step, expected: dict[str, str | None], *, confirmed: bool = False
) -> None:
    # A subsequent fill or a long review prompt can change previously checked controls.
    _check_form(page, step, populated=True, confirmed=confirmed)
    for field in step.fields:
        locator = page.locator(field.selector)
        if locator.count() != 1:
            raise PortalBrowserError("field_changed", "A form field changed")
        _verify_value(locator, field, expected[field.key])
        if not locator.evaluate("el => !el.willValidate || el.validity.valid"):
            raise PortalBrowserError("field_invalid", f"The portal rejected {field.label}")
    action = page.locator(step.populated_selector)
    if action.count() != 1 or not action.is_visible() or not action.is_enabled():
        raise PortalBrowserError("action_changed", "The reviewed action is unavailable")
    if confirmation := step.wait.confirmation:
        panel = page.locator(confirmation.selector)
        if (
            panel.count() == 1
            and panel.is_visible()
            and confirmation.text_contains in " ".join(panel.inner_text().split())
        ):
            raise PortalBrowserError(
                "stale_confirmation", "Acknowledgement text already appears before submission"
            )


def _confirmation_excerpt(text: str, needle: str) -> str:
    compact = " ".join(text.split())
    index = compact.find(needle)
    if index < 0:
        raise PortalBrowserError(
            "confirmation_mismatch",
            "The employer page did not contain the approved acknowledgement",
        )
    start = max(0, index - 120)
    end = min(len(compact), index + len(needle) + 120)
    excerpt = compact[start:end].strip()
    if len(excerpt) > 4096:
        excerpt = compact[index : index + 4096]
    return excerpt


def execute(
    store: Store,
    plan: PortalPlan,
    plan_sha256: str,
    review_sha256: str,
    note: str,
    profile_dir: str,
    *,
    secret_reader=None,
    before_action=None,
    reservation_guard=None,
    headed: bool = False,
    timeout: int = 30_000,
    url_validator=None,
) -> dict:
    """Execute one reserved plan; never mark applied without separate receipt review."""
    if before_action is None:
        raise ValueError("A populated-form final confirmation callback is required")
    if plan.steps[-1].wait.observe_seconds and not headed:
        raise ValueError("Use --headed for the approved visible observation period")
    if not 1000 <= timeout <= 120_000:
        raise ValueError("Timeout must be between 1 and 120 seconds")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise ValueError(
            "Install browser support with uv sync --extra browser and playwright install chromium"
        ) from None
    profile = _profile_directory(store, profile_dir)
    url_validator = url_validator or validate_url
    _check_urls(plan.allowed_urls, plan.allowed_origins, url_validator)
    # A campaign can change during browser preflight. Recheck its queue under
    # the same mutex as parking, then release it before opening the form.
    with reservation_guard if reservation_guard is not None else nullcontext():
        reservation = reserve_submission(store, plan, plan_sha256, review_sha256, note)
    attempt_id = reservation["attempt_id"]
    reader = secret_reader or _hidden_prompt
    try:
        with sync_playwright() as playwright:
            context, persistent = _launch(
                playwright,
                profile,
                plan.allowed_urls,
                plan.allowed_origins,
                headed,
                url_validator,
            )
            try:
                page = context.new_page()
                for index, step in enumerate(plan.steps):
                    if index == 0:
                        page.goto(step.url, wait_until="domcontentloaded", timeout=timeout)
                    elif page.url != step.url:
                        raise PortalBrowserError(
                            "unexpected_url", f"Step {index + 1} did not reach its approved URL"
                        )
                    if step.fields:
                        _wait_for_form(page, timeout)
                    _check_form(page, step)
                    expected_values = dict(reservation["values"][index])
                    for field in step.fields:
                        value = expected_values[field.key]
                        if field.source.kind == "secret":
                            value = reader(field.source.prompt or "Hidden runtime input")
                            expected_values[field.key] = value
                        _fill_field(page, field, value, field.source.kind == "secret")
                    _check_populated(page, step, expected_values)
                    approval = before_action(
                        {
                            "step_index": index,
                            "form_sha256": step.populated_sha256,
                            "review": reservation["review"],
                        }
                    )
                    if approval is not True:
                        raise PortalBrowserError(
                            "confirmation_declined",
                            "Final submission was not explicitly confirmed; no submit action was taken",
                        )
                    verify_reservation(store, plan, attempt_id, plan_sha256, review_sha256)
                    _check_populated(page, step, expected_values, confirmed=True)
                    page.locator(step.populated_selector).click(timeout=timeout)
                    if step.wait.observe_seconds:
                        # There is no trusted success predicate. Leave the result
                        # visible and never infer delivery from navigation or elapsed time.
                        _reject_captcha(page)
                        page.wait_for_timeout(step.wait.observe_seconds * 1000)
                        return finish_submission(
                            store,
                            plan,
                            attempt_id,
                            "uncertain",
                            reason_code="candidate_observation",
                        )
                    if step.wait.url:
                        expected = step.wait.url
                        page.wait_for_url(lambda current: current == expected, timeout=timeout)
                    elif step.wait.selector:
                        page.locator(step.wait.selector).wait_for(state="visible", timeout=timeout)
                    else:
                        confirmation = step.wait.confirmation
                        if confirmation is None:
                            raise PortalBrowserError(
                                "confirmation_missing", "The final step lacks a confirmation rule"
                            )
                        panel = page.locator(confirmation.selector)
                        panel.wait_for(state="visible", timeout=timeout)
                        excerpt = _confirmation_excerpt(
                            panel.inner_text(timeout=timeout), confirmation.text_contains
                        )
                        attempt_dir = store.root / "portal-attempts" / plan.job_id / attempt_id
                        path = attempt_dir / "confirmation.txt"
                        write_private(path, f"{step.url}\n{excerpt}\n", replace=False)
                        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
                        finish_submission(
                            store,
                            plan,
                            attempt_id,
                            "acknowledgement_observed",
                            confirmation_path=str(path.absolute()),
                            confirmation_sha256=sha256,
                        )
                        return {
                            "state": "acknowledgement_observed",
                            "attempt_id": attempt_id,
                            "confirmation_path": str(path.absolute()),
                            "confirmation_sha256": sha256,
                            "confirmation_excerpt": excerpt,
                            "observed_at": now(),
                            "next": "Review the employer excerpt, then record a receipt; applied status was not changed automatically",
                        }
                raise PortalBrowserError("confirmation_missing", "No final confirmation step ran")
            finally:
                try:
                    context.close()
                finally:
                    persistent.close()
    except Exception as exc:
        code = exc.code if isinstance(exc, PortalBrowserError) else "browser_error"
        state = "cancelled" if code == "confirmation_declined" else "uncertain"
        try:
            finish_submission(store, plan, attempt_id, state, reason_code=code)
        except Exception:
            raise PortalBrowserError(
                "attempt_close_failed", "The portal attempt failed and could not be closed cleanly"
            ) from None
        if isinstance(exc, PortalBrowserError):
            raise
        raise PortalBrowserError(
            "browser_error", "Portal automation failed; the attempt was marked uncertain"
        ) from None
