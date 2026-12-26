"""Read-only browser inspection and a durable, single-use human OTP handoff."""

import json
import re
import sqlite3
import time
from enum import Enum
from functools import wraps
from html import escape
from urllib.parse import urldefrag, urljoin, urlsplit
from uuid import uuid4

import typer
from bs4 import BeautifulSoup, Comment, Declaration, Doctype, ProcessingInstruction

from careerkit.models import now
from careerkit.portal import WORKFLOW as PORTAL_WORKFLOW
from careerkit.security import Response, clean_text, safe_fetch, validate_url
from careerkit.storage import Store

browser_cli = typer.Typer(
    help="Inspect public forms and manage single-use OTP handoffs.", no_args_is_help=True
)
_OTP_WORKFLOW = "browser-otp-v1"
_FIELD_LIMIT = 40
_HUMAN_VERIFICATION = re.compile(
    r"recaptcha|hcaptcha|cf-turnstile|challenges\.cloudflare\.com", re.I
)
_CSP = "default-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'"
# Chromium receives only structural markup. No URL, value, handler, style or
# script from the employer is copied into its document.
_TAGS = {
    "form",
    "input",
    "select",
    "option",
    "label",
    "textarea",
    "button",
    "fieldset",
    "legend",
    "span",
    "div",
    "p",
    "section",
    "h1",
    "h2",
    "h3",
}
_ATTRIBUTES = {
    "id",
    "name",
    "for",
    "type",
    "aria-label",
    "aria-labelledby",
    "aria-describedby",
    "role",
    "maxlength",
    "aria-required",
    "aria-hidden",
    "placeholder",
    "autocomplete",
}


def wait_for_attachment(widget, input_selector: str, filename: str, *, timeout: float = 5) -> str:
    """Read attachment evidence in a role-specific upload widget without changing the form."""
    if not filename or any(char in filename for char in ("/", "\\", "\x00")):
        raise ValueError("Expected an attachment basename.")
    if not 0 < timeout <= 30:
        raise ValueError("Attachment verification timeout must be between 0 and 30 seconds.")
    field = widget.locator(input_selector)
    label = widget.get_by_text(filename, exact=True).filter(visible=True)
    deadline = time.monotonic() + timeout
    while True:
        # evaluate_all resolves even when a framework has removed the input.
        selections = field.evaluate_all(
            "(fields) => fields.map(el => Array.from(el.files || [], file => file.name))"
        )
        if len(selections) > 1:
            raise ValueError("Attachment field selection is ambiguous.")
        if selections and selections[0]:
            if selections[0] == [filename]:
                return "file_input"
            raise ValueError("The selected attachment differs from the approved file.")
        if label.count() == 1:
            return "visible_filename"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Could not verify the attachment in its upload widget.")
        time.sleep(min(remaining, 0.05))


def _apply_links(soup: BeautifulSoup, source: str) -> list[str]:
    """Offer a few visible same-origin application links for explicit follow-up."""
    origin = urlsplit(source).netloc.lower()
    links = []
    for link in soup.find_all("a", href=True):
        if not re.match(r"apply\b", link.get_text(" ", strip=True), re.I):
            continue
        try:
            url = urldefrag(urljoin(source, link["href"])).url
            parts = urlsplit(url)
        except ValueError:
            continue
        if (
            parts.scheme == "https"
            and parts.netloc.lower() == origin
            and url != urldefrag(source).url
            and url not in links
            and len(url) <= 2048
        ):
            links.append(url)
        if len(links) == 3:
            break
    return links


def _snapshot(response: Response) -> tuple[str, bool, list[str]]:
    """Reduce a size-limited public response to an inert document for Chromium."""
    if response.content_type not in {"text/html", "application/xhtml+xml"}:
        raise ValueError("The employer returned a non-HTML page. Use browser handoff.")
    soup = BeautifulSoup(response.text, "html.parser")
    if len(soup.find_all(True, limit=20_001)) > 20_000:
        raise ValueError("Form exceeds the inspection limit. Use browser handoff.")
    challenge = bool(_HUMAN_VERIFICATION.search(response.text))
    links = _apply_links(soup, response.url)
    for special in soup.find_all(
        string=lambda s: isinstance(s, (Comment, Declaration, Doctype, ProcessingInstruction))
    ):
        special.extract()
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "template", "object"]):
        tag.decompose()
    # Preserve label relationships and field groups. Keep hidden subtrees hidden.
    for tag in list(soup.find_all(True)):
        hidden = tag.has_attr("hidden") or bool(
            re.search(
                r"display\s*:\s*none|visibility\s*:\s*hidden", str(tag.get("style", "")), re.I
            )
        )
        if tag.name not in _TAGS:
            # Neutralize networking/navigation tags without repeatedly moving
            # the descendants of deeply nested wrappers.
            tag.name = "div"
        attrs = {key: str(value)[:300] for key, value in tag.attrs.items() if key in _ATTRIBUTES}
        # Lever uses sibling divs for custom questions, including mandatory
        # ones. Keep just the two semantic markers rather than arbitrary CSS.
        classes = tag.get("class", ())
        for kind in ("label", "question"):
            if f"application-{kind}" in classes:
                attrs[f"data-ck-{kind}"] = ""
        if tag.has_attr("required"):
            attrs["required"] = ""
        if tag.has_attr("disabled"):
            attrs["disabled"] = ""
        if hidden:
            attrs["hidden"] = ""
        tag.attrs = attrs
        if tag.name == "textarea":
            tag.clear()
    markup = soup.decode(formatter="minimal")
    return (
        f'<!doctype html><meta http-equiv="Content-Security-Policy" content="{escape(_CSP)}">'
        + markup,
        challenge,
        links,
    )


_DOM_FIELDS = """
(limit) => {
  const fields = [];
  let total = 0;
  let otp = false;
  const compact = (s) => (s || '').replace(/\\s+/g, ' ').trim().slice(0, 96);
  const referenced = (node, attr) => (node?.getAttribute(attr) || '').split(/\\s+/)
        .map(id => document.getElementById(id)?.textContent || '').join(' ').trim();
  for (const el of document.querySelectorAll('input,select,textarea')) {
    const type = el.type.toLowerCase();
    if (el.matches(':disabled') || el.closest('[hidden],[aria-hidden="true"]') ||
        ['hidden','submit','button','reset','image'].includes(type)) continue;
    const refs = referenced(el, 'aria-labelledby');
    const question = el.closest('[data-ck-question]')?.querySelector('[data-ck-label]')?.textContent || '';
    const labels = Array.from(el.labels || []).map(l => l.textContent).join(' ').trim();
    const choice = ['radio','checkbox'].includes(type) && question && labels;
    const label = compact(el.getAttribute('aria-label') || refs ||
        (choice ? question.trim() + ' / ' + labels : question) || labels || el.placeholder || el.name || type);
    const group = el.closest('fieldset,[role="group"]');
    const context = [label, referenced(el, 'aria-describedby'), group?.getAttribute('aria-label'),
        referenced(group, 'aria-labelledby'), referenced(group, 'aria-describedby'),
        group?.querySelector('legend')?.textContent].filter(Boolean).join(' ');
    const verification = /\\botp\\b|(?:verification|security|authentication|confirmation)\\s+code|one[- ]time\\s+(?:pass(?:word|code)?|code)/i;
    const segmented = el.maxLength === 1 || /(?:digit|character)\\s+\\d/i.test(label);
    const heading = (el.form || group)?.querySelector('h1,h2,h3,legend')?.textContent || '';
    if (/\\bone-time-code\\b/.test(el.autocomplete) || verification.test(context) ||
        (segmented && (verification.test(heading) || /(?:verify|check) your (?:e-?mail|identity)/i.test(heading)))) {
      otp = true;
    }
    total++;
    if (fields.length < limit)
      fields.push({label, type, required: el.required || el.getAttribute('aria-required') === 'true' ||
        /[✱*]\\s*$/.test(question)});
  }
  return {total, fields, otp};
}
"""


def inspect_form(response: Response, limit: int = 12) -> dict:
    if not 1 <= limit <= _FIELD_LIMIT:
        raise ValueError(f"Choose a field limit from 1 to {_FIELD_LIMIT}")
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise ValueError(
            "Install browser support with uv sync --extra browser and "
            "uv run playwright install chromium. Use browser handoff to open the employer URL."
        ) from None
    markup, challenge, links = _snapshot(response)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(chromium_sandbox=True)
            context = browser.new_context(
                java_script_enabled=False,
                offline=True,
                accept_downloads=False,
                service_workers="block",
            )
            context.route("**/*", lambda route: route.abort())
            page = context.new_page()
            page.set_content(markup, wait_until="domcontentloaded", timeout=10000)
            result = page.evaluate(_DOM_FIELDS, limit)
            browser.close()
    except Error:
        raise ValueError(
            "Chromium inspection failed. Check uv run playwright install --with-deps chromium "
            "or use browser handoff."
        ) from None
    for field in result["fields"]:
        field["label"] = clean_text(field["label"])
    return {
        "url": response.url,
        "inspection": "static_fields" if result["total"] else "manual_browser_required",
        "verification_marker": challenge,
        "same_site_apply_links": links,
        "visible_fields": result["total"],
        "fields": result["fields"],
        "omitted_fields": result["total"] - len(result["fields"]),
        "otp_field_detected": result["otp"],
        **(
            {
                "otp_handoff": "Keep the original employer tab open. If a code has already "
                "been sent, reserve that attempt with career browser otp-start JOB_ID and "
                "enter it once in that same tab. If the tab has closed, leave the application "
                "unconfirmed and close any existing reservation as uncertain."
            }
            if result["otp"]
            else {}
        ),
    }


class OtpOutcome(str, Enum):
    verified = "verified"
    expired = "expired"
    rejected = "rejected"
    uncertain = "uncertain"


def _last_event(db: sqlite3.Connection, job_id: str) -> dict | None:
    row = db.execute(
        "SELECT details,at FROM events WHERE job_id=? AND "
        "json_extract(details,'$.workflow')=? ORDER BY id DESC LIMIT 1",
        (job_id, _OTP_WORKFLOW),
    ).fetchone()
    return {**json.loads(row["details"]), "at": row["at"]} if row else None


def otp_state(store: Store, job_id: str) -> dict:
    store.job(job_id)
    with store.connect() as db:
        return _last_event(db, job_id) or {"state": "unused"}


def advance_otp(store: Store, job_id: str, state: str, session: str | None = None) -> dict:
    """Commit one reservation BEFORE the human action, and never replay it."""
    store.job(job_id)
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        previous = _last_event(db, job_id)
        application = db.execute(
            "SELECT status,applied_at FROM applications WHERE job_id=?", (job_id,)
        ).fetchone()
        if not application:
            raise ValueError("Application tracking record is missing")
        if state == "request_reserved":
            if previous:
                raise ValueError("This application already has an OTP attempt. Check otp-status.")
            if db.execute(
                "SELECT 1 FROM events WHERE job_id=? AND json_extract(details,'$.workflow')=? "
                "AND json_extract(details,'$.state') != 'plan_created' LIMIT 1",
                (job_id, PORTAL_WORKFLOW),
            ).fetchone():
                raise ValueError("This job already has a portal attempt. Check submission status.")
            if application["applied_at"] or application["status"] not in {
                "discovered",
                "shortlisted",
                "drafting",
                "ready",
            }:
                raise ValueError("This opportunity is already submitted or closed")
            session = uuid4().hex
        else:
            if not previous or session != previous["session"]:
                raise ValueError("Use the original OTP handoff session for this application")
            allowed = {
                "request_reserved": {"use_reserved", "expired", "rejected", "uncertain"},
                "use_reserved": {outcome.value for outcome in OtpOutcome},
            }
            if state not in allowed.get(previous["state"], set()):
                raise ValueError("This OTP transition is already used or closed. Check otp-status.")
        data = {"workflow": _OTP_WORKFLOW, "state": state, "session": session}
        at = now()
        db.execute(
            "INSERT INTO events(job_id,at,status,note,details) VALUES(?,?,?,?,?)",
            (
                job_id,
                at,
                application["status"],
                "Application verification handoff",
                json.dumps(data),
            ),
        )
    return {**data, "at": at}


def _guarded(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ValueError, OSError, sqlite3.Error) as exc:
            typer.echo(f"Error: {exc}", err=True)
            raise typer.Exit(1) from None

    return run


def _output(data: dict) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def _job_url(job_id: str, override: str | None) -> str:
    job = Store().job(job_id)
    url = override or job.source_url
    if not url:
        raise ValueError("This posting has no URL. Supply its employer's public form with --url.")
    return url


@browser_cli.command("inspect")
@_guarded
def inspect(
    job_id: str, url: str | None = None, limit: int = typer.Option(12, min=1, max=_FIELD_LIMIT)
):
    """Read a permitted form and summarize its Chromium DOM; output labels are untrusted."""
    target = _job_url(job_id, url)
    response = safe_fetch(target, respect_robots=True)
    _output(inspect_form(response, limit))


@browser_cli.command("handoff")
@_guarded
def handoff(
    job_id: str,
    url: str | None = None,
    open_tab: bool = typer.Option(False, "--open", help="Open a tab in your default browser."),
):
    """Give the candidate a persistent employer tab for interactive steps."""
    target = _job_url(job_id, url)
    validate_url(target)
    opened = False
    if open_tab:
        import webbrowser

        opened = webbrowser.open_new_tab(target)
    _output(
        {
            "job_id": job_id,
            "open_in_browser": target,
            "opened": opened,
            "next": "Review the destination and complete the application yourself. "
            "If verification is required, keep this tab open and run browser otp-start.",
        }
    )


@browser_cli.command("otp-status")
@_guarded
def otp_status(job_id: str):
    """Read the current reservation and session after interruption."""
    _output(otp_state(Store(), job_id))


@browser_cli.command("otp-start")
@_guarded
def otp_start(job_id: str, yes: bool = typer.Option(False, "--yes")):
    """Reserve the only code request before using the employer's control."""
    store = Store()
    job = store.job(job_id)
    if not yes:
        typer.confirm(
            f"Reserve one verification attempt for {job.company} / {job.title}?", abort=True
        )
    data = advance_otp(store, job_id, "request_reserved")
    _output(
        {
            **data,
            "next": "Request the code once in the employer tab if it hasn't already "
            "been sent. Keep that tab open. Do not request a second code.",
        }
    )


@browser_cli.command("otp-use")
@_guarded
def otp_use(job_id: str, session: str, yes: bool = typer.Option(False, "--yes")):
    """Reserve the single entry before the candidate types the code in the original tab."""
    store = Store()
    job = store.job(job_id)
    if not yes:
        typer.confirm(
            f"Are you in the original {job.company} tab with its fresh unused code?", abort=True
        )
    data = advance_otp(store, job_id, "use_reserved", session)
    _output(
        {
            **data,
            "next": "Enter the code once in that employer tab. Record its outcome "
            "with browser otp-finish.",
        }
    )


@browser_cli.command("otp-finish")
@_guarded
def otp_finish(job_id: str, session: str, outcome: OtpOutcome):
    """Close the handoff permanently. Verification alone does not establish submission."""
    _output(advance_otp(Store(), job_id, outcome.value, session))


@browser_cli.command("browse-plan")
@_guarded
def browse_plan(
    job_id: str,
    origin: list[str] = typer.Option(
        ..., "--origin", help="Reviewed public origin; repeat up to three times."
    ),
    field: list[str] = typer.Option(
        ..., "--field", help="Missing discovery field; repeat up to six times."
    ),
    reason: str = typer.Option(..., help="Why public API/static inspection was insufficient."),
    reviewed_url: str | None = typer.Option(
        None, help="Explicitly reviewed exact URL for this requisition."
    ),
):
    """Prepare a bounded read-only OpenCode Browse handoff; does not launch or pair a browser."""
    from careerkit.browser_discovery import create_plan

    _output(create_plan(Store(), job_id, origin, field, reason, reviewed_url))


@browser_cli.command("browse-record")
@_guarded
def browse_record(observation_json: str):
    """Record a sanitized external browser observation without changing job or application state."""
    from pathlib import Path

    from careerkit.browser_discovery import record_result

    _output(record_result(Store(), Path(observation_json)))
