# Discovery, review and receipts

## Start a fresh search

A new run queries the public provider with the requested scope. Choose a
catalogue query and country, or a named employer's board. Repeat a query or
board option for additional sources in the same run.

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

## Resume or replace a blocked role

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

## Select, review and apply

Use `$career-apply` with the selected job ID. Show the exact draft, requirement
coverage and gaps. Review factual grounding and writing quality independently,
revise when needed, and run `career applications review JOB_ID`. Show the final
version and obtain the candidate's explicit approval before export.

The candidate submits the reviewed package on the employer's site and makes
any required attestations. The candidate controls uploads, consents and
verification. When the portal requests a code, the candidate requests it once
and enters it in the same session, without saving it. A rejected or expired code
requires a new decision. Park applications with unresolved logins, CAPTCHA,
eligibility, terms or screening questions.

## Record results

Record an employer confirmation with the exact job ID and channel.

```bash
uv run career applications receipt add JOB_ID --kind application_id --value EMPLOYER_RECEIPT --channel ats
uv run career applications status JOB_ID applied
```

Distinguish an employer receipt from a sent email that still awaits an
acknowledgement. A shortlist, reviewed export, clicked button or disappeared form
provides no confirmation of receipt. Review legacy screenshots and emails before
recording evidence. Personal documents and correspondence stay in private storage.
