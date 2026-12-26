# Discovery, review and receipts

## Quiet targets

Use the [quiet campaign guide](quiet-campaigns.md) when a candidate specifies a
number of submissions. The command never asks for input. The candidate must
personally configure any standing permission before the run. Without it, the
runner prepares drafts locally. Keep interactive and quiet runs separate.

```bash
uv run --extra browser career batch apply --quiet --count 100 --query "software engineer"
uv run career batch status
uv run --extra browser career batch continue RUN_ID --add-run SECOND_SEARCH_ID
```

## Interactive submission target

For an application request, start with `$career-apply` in Codex or run the
commands below from the checkout. Keep the run ID and job ID printed by the CLI.
Replace uppercase placeholders with the actual values from this run.

```bash
uv run career batch apply --count 100 --query "software engineer" --query "AI engineer"
uv run career batch status RUN_ID
uv run career applications show JOB_ID
```

`apply` accepts the search filters below and defaults to the profile's saved
target roles. It opens a fresh search and prepares the first eligible job's
draft and deterministic review. If you already have a shortlist you want to
use, run `uv run career batch next RUN_ID` on that search instead. Keep the same
run ID across restarts. `status` reads local progress without launching a browser.
Use the returned `stage` to decide what to do next.

| Stage | Next step |
| --- | --- |
| `profile_review` | Inspect and confirm profile evidence, then resume the same run with `batch next RUN_ID`. |
| `ready_to_advance` | Run `batch next RUN_ID` to prepare the next eligible job. |
| `revision_required` or `package_review` | Check the draft, revise as needed and obtain approval for that version. |
| `portal_ready` | Inspect the exported files and check the form destination. |
| `mapping_required` | Complete the missing entries in the private mapping. |
| `plan_review` | Inspect the exact plan and seek separate authorization for one attempt. |
| `awaiting_evidence` | Reserved or acknowledged attempts occupy all remaining slots. Check employer confirmations before proceeding. |
| `needs_more_sources` | Run `batch next` to check for replacements, then add a fresh search if still exhausted. |
| `complete` | Report confirmed jobs and stop. |

The initial search keeps a rolling queue of up to five jobs. A reserved
attempt or observed acknowledgement holds a slot for reconciliation. An
uncertain, cancelled or rejected attempt stays in history while the queue
moves on. Use `batch next` to refill from saved postings. A linked search must
be newer and use the same candidate profile. Its selected roles belong to one
campaign. CareerKit excludes closed, previously attempted and already prepared
roles when linking. Profile corrections trigger fresh screening of remaining
matches and can require a new draft.

### Review and export

Check the role, employer, eligibility, evidence links and missing requirements.
Have an independent reviewer check the exact resume and letter. Inspect any
revision with `applications show` and rerun `applications review` before approval.
After the candidate approves the displayed version, record it and advance.

```bash
uv run career applications approve JOB_ID --version N
uv run career batch next RUN_ID
```

Inspect the exported PDFs and validation results. Keep the full evidence report
private. To move past a role with unresolved restrictions or an unsupported form,
run `uv run career batch next RUN_ID --park JOB_ID`. When matches run out, search
another board or query using `batch search`, then run
`uv run career batch next RUN_ID --add-run SECOND_SEARCH_ID` under the original target.

### Prepare the employer form

Install the [browser dependencies](browser.md) once. Verify the exact employer,
requisition and application URL. Campaigns support a single form with a direct
resume PDF upload. They use the approved export's `resume.pdf`. Forms requiring
multiple steps, multi-select fields, account access or CAPTCHA can block this flow.
Use a confirmation rule supported by the
employer form or its documented behavior. The selector and text below are
fictional.

```bash
uv run --extra browser career batch portal RUN_ID JOB_ID \
  --confirmation-selector '#success' --confirmation-text 'Application received'
```

When the employer doesn't publish a confirmation message, the candidate can
choose visible observation on a desktop with Chromium. Use this command in
place of the selector example, then include `--headed` on `batch submit`.

```bash
uv run --extra browser career batch portal RUN_ID JOB_ID --observe-seconds 30
```

The reviewed plan includes the chosen 5–120 second viewing period after the
single confirmed click. Capture the employer confirmation while the window
is open. CareerKit records the result as `uncertain` until the candidate supplies
evidence. Never repeat the attempt. Park the role if neither option works.

The browser captures one form at the saved application URL. It can suggest a
full name, an approved email or phone, the exported resume PDF, and an
unambiguous submit action. It proposes leaving other optional fields blank.
Review the generated mapping, especially uploads and split name fields.

A complete mapping produces a plan for review. For unresolved entries, check
the labels, options and required answers with the candidate. Replace missing
values in the private mapping using the [approved source formats](browser.md).
Never guess qualifications, legal answers, salary, consent, destinations or
employer responses. If the native Submit button targets a different URL,
inspect the destination in the descriptor. Include it in `allowed_urls` only
after verifying it. A new origin also requires `allowed_origins` and the
candidate's `origin_note`. Use the returned paths to finish planning.

```bash
uv run --extra browser career batch portal RUN_ID JOB_ID \
  --descriptor /private/path/descriptor.json --mapping /private/path/mapping.json
```

### Authorize one attempt

Show the candidate the employer, job, documents, file hashes, form destinations,
field values, attestations, exact action and review hashes. Obtain separate
authorization for that specific application and exact plan before running the
following interactive command. Replace the note with the actual decision.

```bash
uv run --extra browser career batch submit RUN_ID JOB_ID \
  --plan-sha256 PLAN_HASH --review-sha256 REVIEW_HASH \
  --note 'Candidate authorized this reviewed job and plan' --yes
```

The browser can transmit fields or an upload while filling. The candidate must
review the populated form and personally answer the final submission prompt.
Use hidden input for any runtime secret. Stop on an unsupported challenge.
After an interruption or ambiguous response, check the recorded state and
continue to a different job. Never repeat an uncertain submission.

```bash
uv run career browser submission status JOB_ID
uv run career batch status RUN_ID
uv run career batch next RUN_ID
```

Record [candidate-supplied confirmation](#record-results) when available. A
campaign counts a job once with a portal or ATS receipt. Prepared applications,
attempts, browser acknowledgements and legacy self-reported statuses carry no
credit. Check the remaining target after recording evidence.

## Search for a shortlist

A new run queries the public provider with the requested scope. Choose a
catalogue query or a named employer's board. Restrict geography only when
requested. Repeat a query or board option for additional sources in the same run.

```bash
uv run career batch search --query "backend engineer" --query "AI engineer" --country in --count 30
uv run career batch search --provider greenhouse --board EMPLOYER_BOARD --role Engineer --location Bengaluru
```

Each run prints its ID. Its private directory under CareerKit's data directory
contains source snapshots and a run.json with shortlisted jobs, evidence, gaps,
parked roles, exclusions and source failures. The requested count is a maximum.
The summary shows how many distinct postings were screened and the reasons for exclusion.
Up to five incomplete postings appear separately for manual research. Those postings
are outside the shortlist. Freehire reads use CareerKit's public provider,
including its facet checks and rate-limit handling. Catalogue links must resolve
through the safe fetcher to a page naming the role and offering an application
route. Confirm the employer, current requirements and eligibility during review.

The shortlist requires at least one demonstrated match, a known required skill,
sufficient required-skill coverage (default 0.6), and eligibility checks that
allow consideration. Compare the saved evidence to each role's actual must-haves.
The current tracker and previous selections in this candidate's store provide
duplicate checks. If historical batches are stored separately, pass
`--history-root /path/to/previous/private/batches` for this candidate.

### Resume a search or replace a blocked role

```bash
uv run career batch resume RUN_ID
uv run career batch resume RUN_ID --park JOB_ID
```

A named resume restores completed source snapshots and per-role decisions. Parking
a role advances to the next available match. A prior verification attempt also
parks a role on resume; existing applications move to the handled list. Read each failed source or role in
the checkpoint before deciding whether to try a different source. An interrupted
source read may repeat on resume. When the eligible pool runs out, start a new
search with more employers or different queries.

## Apply to a single selected job

Use `$career-apply` with the selected job ID. Show the exact draft, requirement
coverage and gaps. Review factual grounding and writing quality independently,
revise when needed, and run `career applications review JOB_ID`. Show the final
version and obtain the candidate's explicit approval before export.

The candidate may submit the reviewed package manually, or separately authorize
one automated attempt through `career browser submission`; a batch request or
package approval is not submission approval. Automation binds the exact package,
verified export, form descriptor, plan and redacted review hashes. It fills only
mapped approved facts and explicitly approved candidate values, then shows the
populated fields, upload filenames, destination and attestations for a distinct
final confirmation before Submit. Unmapped fields, new claims, salary or work
authorization questions, consents and changed forms stop the attempt.

The candidate controls uploads, consents and verification in either path. Runtime
secrets and a verification code use hidden interactive input only, in memory;
CareerKit does not read existing browser credential/cookie stores or request a
second code. A rejected, expired or ambiguous code requires a new decision. Park
applications with unresolved logins, CAPTCHA, eligibility, terms, screening
questions or unapproved cross-origin redirects. See `docs/browser.md` for the
exact commands and DNS-pinned incognito browser boundary.

## Record results

Record the employer confirmation the candidate supplies with the exact job ID
and actual channel (`ats` or `portal` for a board application). Use the package
version that was sent when known. The first receipt moves an open application
to applied automatically.

```bash
uv run career applications receipt add JOB_ID --kind application_id \
  --value EMPLOYER_RECEIPT --channel ats --package-version N
uv run career applications receipt list JOB_ID
uv run career batch status RUN_ID
```

Keep employer evidence in private storage. The browser's
`acknowledgement_observed` event records an attempt outcome. Never promote
that event to a receipt automatically. The tracker stores supplied evidence
and cannot independently authenticate an employer response.
