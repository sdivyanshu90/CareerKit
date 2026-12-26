# Quiet application targets

Ask Codex to `$career-apply Apply to 20 fresh backend engineer jobs` or run the
command below. The profile needs approved facts. Use repeated `--query` options
or omit them to use the roles in your profile. The target accepts any positive
whole number.

```bash
uv run --extra browser career batch apply --quiet --count 20 --query "backend engineer"
```

With no valid permit at startup, CareerKit can only prepare local drafts. With
a permit it can submit eligible applications without questions. The decision to
install one belongs to the candidate. A job count never creates one.

## Before enabling unattended submission

Review your profile, especially contact details, work history, links and project
facts. Check each employer's legitimacy, job-board terms, eligibility and hiring
location. A board can retain everything in a PDF. Use this mode only on boards
where you authorize this behavior. For applications requiring individual review,
use the [interactive workflow](operating-rules.md#interactive-submission-target).

Install [browser support](browser.md) and prepare a private JSON file outside the
repository. This example uses a fictional employer and an intentionally unusable
domain. Use real values only in private storage.

```json
{
  "expires_at": "2027-01-15T00:00:00+00:00",
  "min_score": 80,
  "max_attempts": 2,
  "rules": [{
    "company": "Fictional Lab",
    "titles": ["Backend Engineer", "Software Engineer I"],
    "locations": ["Worldwide remote"],
    "url_prefix": "https://careers.example.invalid/fictional-lab/jobs",
    "confirmation_selector": "#confirmation",
    "confirmation_text": "Application received"
  }]
}
```

The candidate installs the file once before starting a new campaign. This grants
advance permission to tailor, review, export and submit within its rules without
stopping for per-job decisions. Installation itself sends nothing.

```bash
uv run career batch permit /private/path/boards.permit.json --allow-submissions
uv run --extra browser career batch apply --quiet --count 2 --query "Backend Engineer"
```

- Exactly one rule must match. Employer, title and location use whole values
  with normalized whitespace and case. The URL must use the exact HTTPS host
  and literal path or a descendant path. Use the narrowest path possible.
  Wildcards, URL escapes, query strings and fragments are rejected. Only use
  a known employer acknowledgement selector and text.
- The score threshold defaults to 70. All parsed required skills must have
  evidence in both the profile and selected document. A score cannot resolve
  unknown qualifications. Automated review checks evidence and document
  integrity. It cannot replace human judgment on style or job suitability.
- The permit is bound to the profile at installation. The time limit includes
  a timezone. The lifetime attempt budget spans campaigns sharing that permit
  digest. Reservations consume it even if interrupted or cancelled. A changed
  profile or permit stops further dispatch. Installing a permit later never
  upgrades an earlier local-only run.
- Revoke future use with `uv run career batch revoke-permit`. Revocation cannot
  recall a request already dispatched.

## What happens during a run

1. Search worldwide by default. A global catalogue run also checks employer
   boards you already follow for matching role terms. Catalogue country,
   seniority or work-mode filters disable this extra search. Direct ATS searches
   still support `--provider` and `--board`. Repeated job and application URLs,
   prior attempts, failed eligibility checks and unsupported sources are excluded.
2. Rank matches and tailor each draft from approved evidence. Keep relevant
   employment and project context. Store a deterministic review and the exact
   version privately. Permit decisions are labeled separately from human reviews.
3. For eligible in-scope submissions, inspect the blank employer form, export
   and check the PDFs, then bind package, export, form, field values, plan and
   review hashes. Only the résumé PDF is attached. The local letter stays private.
   The résumé can include approved phone, email and portfolio links.
4. Supported boards show the exact job title in one visible H1 and use one native multipart form,
   with required full name and email, one résumé upload, and optionally a required
   phone field. The action must POST to the exact same URL. The browser disables
   page scripts, checks ownership of every control and verifies the filled form
   and permit again before dispatch. It skips redirects, script-driven forms,
   additional fields, login, CAPTCHA, OTP, consent and custom questions.
5. Park failures and move to replacements. Never replay a reserved submission.
   Uncertain results and acknowledgements hold capacity because the employer
   might have received the application. Neither earns confirmation credit.

## Completion and recovery

Ordinary execution produces no interactive prompts or interim progress output.
The runner exits when available work ends. It does not keep a background worker,
poll an inbox or send messages. Operational errors can still appear on stderr.

Record employer evidence supplied by the candidate using the
[receipt workflow](operating-rules.md). For example, replace the placeholders
with a genuine job ID and employer application ID.

```bash
uv run career applications receipt add JOB_ID --kind application_id --channel ats --value EMPLOYER_APPLICATION_ID
```

Only distinct, fresh portal or ATS evidence counts. Reusing an ID or screenshot,
recording email delivery, observing a browser message, or changing status manually
does not satisfy the target. Recording the final receipt or continuing after it
is stored emits one line once, for example `20/20 of applications confirmed`.

Use these commands for explicit status checks or recovery.

```bash
uv run career batch status
uv run --extra browser career batch continue
uv run career batch search --query "software engineer" --count 20
uv run --extra browser career batch continue RUN_ID --add-run SECOND_SEARCH_ID
```

Omitting the ID selects the last started quiet campaign. Private run files live
under `batches/RUN_ID`. A named interactive campaign can switch permanently to
local-only quiet preparation with `batch continue RUN_ID --prepare-only`.
To reconcile a separate attempt made after a campaign started, use
`batch include RUN_ID JOB_ID`. This links existing evidence without sending
anything or creating a receipt.

| Stage | Meaning |
| --- | --- |
| `prepared_only` | Local drafts are ready. No upload permission was bound. |
| `needs_more_sources` | The current pool is exhausted. Link a fresh search in scope. |
| `permit_inactive` | The permit expired, changed, was revoked or exhausted its attempt budget. |
| `profile_review` | No approved profile evidence is available. |
| `history_incomplete` | Duplicate checks failed. Repair unreadable private history first. |
| `awaiting_evidence` | The remaining capacity is held by pending attempts. |
| `complete` | The target has enough distinct employer receipts. |
