# Inspect a form in Chromium

Install the optional browser dependencies once in the checkout.

```bash
uv sync --locked --extra browser
uv run --extra browser playwright install chromium
uv run --extra browser career browser inspect JOB_ID
```

On a Linux host missing Chromium system libraries, use `uv run --extra browser playwright install --with-deps chromium`. Playwright documents the supported platforms and installation options. [Playwright browser installation](https://playwright.dev/python/docs/browsers)

Use the job ID returned by `career jobs import` or `career jobs search`. If the posting links to a separate employer form, supply its exact public HTTPS URL with `--url`. CareerKit reads the page through its DNS-pinned, robots-aware fetcher. Sandboxed Chromium renders a local copy of the form structure in a fresh offline context. The snapshot strips field values, active content and network destinations. The browser reads label associations, field types, required states and potential verification fields. It also returns up to three same-site application links for you to inspect explicitly. A verification marker identifies CAPTCHA-related markup and can occur on a readable, usable form. Output defaults to twelve fields. Set `--limit` from 1 through 40 to adjust the size.

A page that builds its form in JavaScript, embeds it in an iframe or requires login can return an empty or partial field list. Stylesheets can also affect which controls the employer shows in your browser. Use the employer URL for the actual application. This command validates its public destination and prints the handoff link.

```bash
uv run career browser handoff JOB_ID --open
```

With `--open`, the tab belongs to your default browser and survives a CareerKit restart. Without the flag the command prints the validated URL. If a desktop browser is unavailable, open that link on your device. Review the requested fields and complete the form there. Keep the tab open until you see a confirmation, rejection or expiry. Receipt capture stays separate. Save the employer's confirmation with `career applications receipt add` after submission.

## One verification attempt per application

Use the same CareerKit private storage and keep the original employer tab open throughout verification. Reserve the attempt **before** clicking the employer's send-code button. If that page already sent the code automatically, reserve the attempt as soon as it appears and use that code.

```bash
uv run career browser otp-start JOB_ID
uv run career browser otp-status JOB_ID
uv run career browser otp-use JOB_ID SESSION
uv run career browser otp-finish JOB_ID SESSION verified
```

`otp-start` names the employer and asks for confirmation. Copy its printed `session` identifier for subsequent commands. You request the code in the employer tab, read it from your device and type it directly into that same tab immediately after confirming `otp-use`. The only values kept in CareerKit are the job, handoff identifier, state and event timestamp. An employer may send a code automatically or demand another challenge. Mark the attempt `expired`, `rejected` or `uncertain` as appropriate and move on to another job.

CareerKit commits the reservation before showing the next action. Concurrent commands and CLI restarts read the same SQLite events. A crash after a reservation leaves it spent. Use `otp-status` to recover the handoff identifier. Continue only when you know the original tab and the current step. Otherwise use `otp-finish JOB_ID SESSION uncertain`. The guard covers this local job record and database history. Actions taken independently in an employer portal, or against an older restored backup, are outside its visibility. A verification event leaves the submission count unchanged.

## Test the optional integration

The unit suite exercises consent, duplicate calls, retention across restart and backup, and per-role isolation. Run the additional Chromium check after installing the browser. It renders a fictional form containing ordinary fields, hidden inputs, a script, an external frame and private-network markup. The test uses local input and inspects the bounded DOM result.

```bash
CAREERKIT_TEST_CHROMIUM=1 uv run --extra browser pytest -q tests/test_browser_workflow.py
```

A read-only check on 2026-11-28 fetched Cin7’s public Pune form, rendered its sanitized HTML with Playwright 1.65.2 and Chromium 159, and found 19 controls. With a field limit of two, the response reported the résumé upload and name fields as required, with 17 additional fields omitted. The detector flagged verification markup and found no OTP input on the initial form. The form received no candidate data. [Cin7 Junior Software Engineer form](https://jobs.lever.co/cin7/510ff0bd-2b01-4645-bf6f-89be209ad154/apply)

## Diagnosing a form that stays open

A browser operator can verify a candidate-selected file with `wait_for_attachment`.
Pass the stable container for the résumé control and its filename badge. Keep the container
narrow enough to exclude the cover-letter field and unrelated attachments.

```python
from careerkit.browser import wait_for_attachment

widget = page.locator("#resume-widget")
evidence = wait_for_attachment(widget, "input[type=file]", approved_pdf.name)
```

The read-only check accepts a single matching file on the input or an exact visible
filename after the site replaces that input. A timeout or a different selected file
requires parking the attempt. An attachment confirms only the displayed selection.
The employer must separately acknowledge the application to establish submission.

During an authorized live test, a hosted form remained visible after a single submit click. It showed neither an acknowledgement nor a validation error. The saved page could establish what the candidate saw, but could not establish delivery. The attempt was parked.

For a candidate-operated handoff, compare the visible state before and after the click. Check the form's field-level validation, alerts, confirmation panel and any new tab. Where browser diagnostics are available, retain the request outcome and HTTP status only. Request bodies, cookies, signed URLs and verification codes contain private information. An HTTP status describes the transport outcome. Delivery requires an employer acknowledgement. Save the employer's explicit acknowledgement privately. If it is absent, keep the attempt uncertain and move to another opening.

Ashby lets employers configure confirmation messages and emails. Reconciliation can use the candidate's original application tab or an employer acknowledgement they supply. [Ashby job-board configuration](https://docs.ashbyhq.com/job-board-configuring-your-setup) · [Ashby email configuration](https://docs.ashbyhq.com/email-template-creation-and-management)

A verification form may split the code into individual character boxes. When
the inspected markup identifies a verification code, `browser inspect` includes
`otp_handoff` with the original-tab instructions. The inspector reads a local
snapshot and cannot restore a tab closed by another process. If the employer
already issued a code and the original tab is gone, leave the application
unconfirmed and finish any existing local reservation as `uncertain`.

## Optional OpenCode Browse discovery handoff

CareerKit can prepare and record a bounded **read-only discovery handoff** for an
OpenCode Browse MCP connection already configured in Codex. It does not install,
pair, launch or control Browse, and it never reads your personal browser sessions.
This is a contract between the CLI and an external client, not an automatic fallback.

Use it when a public API or static inspector leaves a decision-relevant field unknown:

```bash
uv run career browser browse-plan JOB_ID \
  --origin https://example.org \
  --field remote --field sponsorship \
  --reason "Public posting renders these details only after JavaScript"
```

The command validates public destinations and writes a request under private storage
at `browser-discovery/REQUEST_ID.json`. The request includes the URL, explicitly
reviewed origins, requested fields, creation/expiry times and a fixed budget: one
navigation, six tool calls and 60 seconds. A request expires after 15 minutes. Up to
three origins and six unique fields are supported: `role_id`, `open_status`, `remote`,
`sponsorship`, `upload_available` and `required_labels`. No candidate profile or
application documents are included.

The result URL must match the plan's exact URL, including its path, query and fragment.
A matching host alone is insufficient: another requisition on that host is rejected.
If an employer redirects to a different URL, review that specific destination and create
another plan with `--reviewed-url https://example.org/apply/role-one`. This records the
original posting URL and the explicitly reviewed target; it does not silently follow
or approve an alternative requisition.

Before using a live connection, the operator must verify its actual MCP handshake and
tool schema, use a dedicated profile without personal sessions, and enforce public
origin restrictions outside the model, including redirects and subrequests. A request
file does not supply those browser controls. The fetcher's DNS pinning does not protect
live browser subrequests. If these prerequisites are unavailable, keep the request
unexecuted and use a permitted manual source instead.

Give the request to the configured client. Inspect only the selected public job region;
stop on login, CAPTCHA, access restrictions, ambiguity or the budget limit. Do not type,
upload, submit, inspect cookies or capture traffic. Return only requested fields and
short supporting excerpts; exclude entered field values, screenshots and raw DOM.
The client should write a private JSON file in this shape:

```json
{
  "request_id": "REPLACE_WITH_32_CHARACTER_REQUEST_ID",
  "canonical_url": "https://example.org/jobs/one",
  "outcome": "observed",
  "observations": [
    {"field": "remote", "value": "Unclear", "evidence": "The posting names a city but does not state a work arrangement."}
  ],
  "uncertainty": "Confirm work arrangement with the employer.",
  "tool_calls": 2,
  "elapsed_seconds": 8
}
```

Then record it:

```bash
uv run career browser browse-record /private/path/observation.json
```

The strict schema rejects unrequested fields, extra payload keys, hidden controls,
excess length, expired/reused requests, out-of-origin or wrong-requisition destinations and reported budget
overruns. Stopped outcomes (`restricted`, `closed`, `uncertain`) require a reason.
Results remain untrusted source observations; this command does not change the job,
candidate evidence, application status or submission count. Inspect the result before
correcting structured posting fields through `career jobs update`.

Limits: recorded counters are client attestations, not proof of runtime enforcement.
Free-text excerpts still require privacy review; schema validation cannot detect every
personal value or malicious instruction. These JSON checkpoints are separate from the
SQLite tracking backup. Tests exercise the offline contract and competing writers;
no live Browse pairing or end-to-end browser execution is claimed.


### Verified MCP readiness checkpoint (8 December 2026)

A disposable local install of `@opencode/browse` **0.3.1** successfully completed an
actual stdio MCP `initialize` and `tools/list` exchange. The server identified itself
as `browse` version `0.3.1`, negotiated protocol `2024-11-05`, and enumerated three
tools: `execute`, `status`, and `tabs`. No browser tools were called. The native binary
ran with an isolated `OPENCODE_BROWSER_HOME` under `/tmp`, automatic relay startup,
update checks and Firefox discovery disabled; the process was terminated after the
exchange. No extension was paired, browser opened, normal agent configuration edited,
or personal browser profile used.

This verifies transport and tool discovery only. It does **not** verify a connected
browser, public-page access, enforcement of the handoff's read-only policy, destination
restriction, or successful job discovery. In particular, the enumerated `execute` tool
supports actions beyond reading. CareerKit's request is not an authorization to use
those broader actions. Its no-login/no-CAPTCHA-bypass/no-upload/no-submission policy
continues to apply regardless of upstream tool descriptions.

Upstream documents the `browse mcp` stdio entry point and separate extension pairing.
See [OpenCode Browse source and setup](https://github.com/anomalyco/browse#install).
The normal `browse install` setup command modifies agent configuration and pairs a
browser; it was intentionally not run for this checkpoint.
