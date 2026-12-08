# Why discovery stalls and where a browser helps

Research checkpoint, 8 December 2026. The decision is to recover qualified jobs lost during screening, broaden discovery through public feeds, then pilot OpenCode Browse for unresolved public pages. A browser changes what the system can observe after it has a URL. It does little for candidate recall if the shortlist is already empty.

## Evidence from the current system

A private December 7 run completed three source queries. Each returned 70 rows and zero eligible selections. The exclusion counts reconcile to all 210 rows.

| Recorded reason | Rows |
|---|---:|
| No structured required skills | 106 |
| Required qualification lacks evidence | 59 |
| Insufficient required-skill evidence | 23 |
| LinkedIn source | 10 |
| Unmet hard constraint or qualification | 7 |
| Repeated result in this search | 5 |

The first two reasons account for 165/210 rows (79%). The code kept five examples across those reasons for manual review. That makes eligibility hard to investigate after the fact. These are retrieval rows from one run. The count cannot establish how many roles were actually suitable, or what share of the entire campaign failed for each reason. A human-labeled replay is required to estimate missed matches. The older 25-job benchmark repeatedly fetched a fixed URL set and measured downstream operation. Its successful retrieval rate measures a different task from discovering fresh eligible openings. [Screening implementation](../src/careerkit/batches.py) · [Historical benchmark](live-refresh-benchmark.md)

Freehire already accepts an offset, but batch search calls it once per term at the default offset. Each provider call also reads facets. A new run ID can therefore re-fetch the same result window and facets. Greenhouse and Lever take known employer identifiers. Lever uses one global-region list URL. The current CLI summary already caps selected rows at five, so reducing that summary alone is unlikely to fix expensive web browsing. The repository supplies no per-stage model-token baseline for this comparison. [Providers](../src/careerkit/jobs.py) · [Batch processing](../src/careerkit/batches.py)

## Source strategy

| Source | Appropriate use | Implementation decision |
|---|---|---|
| Cross-employer catalogue | Discover unfamiliar employers across several titles | Cache facets per run. Advance page offsets within a request budget. Save page identities and cursor atomically. Stop on exhaustion, repeated pages, sustained low novelty, or a rate limit. On later days overlap recent pages to catch new and edited jobs. |
| Public employer ATS | Refresh known companies and verify requisitions | Maintain an employer-to-board registry with provenance and region. Refresh public lists cheaply, retain first-seen and last-seen timestamps, and use stable provider, tenant and requisition IDs. Keep a URL fallback and inspect ambiguous cross-board matches. |
| Search engine | Discover new employer boards and bespoke career sites | Search role synonyms, locations and explicit sponsorship language under a fixed query budget. Resolve each result to an employer page. Cache the board identity for the next run. Snippets alone cannot establish eligibility or availability. |
| Employer structured markup | Extract facts missing from a catalogue row | On promising candidates, parse JobPosting JSON-LD, visible description, closing date, work location and applicant-location requirements. Retain exact evidence and retrieval time. If structured and visible statements disagree, send for review. |
| Interactive browser | Inspect a short list of JS-rendered public postings or role-specific forms | Escalate only after public API and static inspection leave a decision-relevant field unresolved. Stop on access restrictions. Record the unresolved reason once. |

Greenhouse documents public listing and individual-job reads, including optional application questions on individual jobs. Lever documents regional hosts and pagination. Ashby exposes published jobs, workplace type, secondary locations, application URLs and optional compensation. Use the listed flag when building an index. These APIs are employer-scoped; a board registry and new-employer discovery serve complementary purposes. [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html) · [Lever Postings API](https://github.com/lever/postings-api) · [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api)

For international discovery, evaluate three distinct routes: local employment in the target country, remote employment open to the candidate’s residence, and relocation with employer sponsorship. For each route store eligible, ineligible or unknown with a source excerpt. Remote status alone cannot establish hiring jurisdiction. Relocation assistance alone cannot establish sponsorship. Structured location and expiry fields can accelerate screening, with employer wording taking precedence during review. [Google JobPosting field guidance](https://developers.google.com/search/docs/appearance/structured-data/job-posting)

## OpenCode Browse inside a Codex workflow

OpenCode Browse is a separate browser MCP server and extension that supports Codex. Keep the existing Python provider and scoring code. Today CareerKit's optional Playwright inspector fetches a page through its safe fetcher and reconstructs its form in an offline Chromium context. A client-rendered page can consequently return an empty field list. Browse can inspect the live rendered page, but its access to a real browser profile changes the privacy boundary. [Current browser architecture](browser.md) · [OpenCode Browse](https://opencode.ai/product/browse)

For an opt-in pilot, use a dedicated Chromium profile with no personal sessions. Upstream documents installing for a single agent with `npx @opencode/browse install -a codex`, pairing the extension and reloading the client. On WSL, verify the Codex-side MCP process and the desktop browser can actually pair before enabling the workflow. Upstream supports tool discovery through the client. Verify the installed tool schema before binding the skill. The local command named `browse` here resolves to `xdg-open`; its presence is insufficient for a readiness check. The pilot requires a successful MCP handshake and a public-page smoke test. [Upstream setup and pairing](https://github.com/anomalyco/browse#install)

The proposed skill would take a vetted employer URL and a short list of missing fields. Inspect only the job region or application form. Return the canonical URL, role ID, remote/sponsorship evidence, upload availability, required field labels and a bounded reason for uncertainty. Persist sanitized observations with timestamps. Exclude field values, cookies, screenshots, traffic captures, candidate profiles and raw DOM from routine output. Use a separate browser profile and enforce destination restrictions outside the model before enabling access to arbitrary sites; the current fetcher’s DNS protections do not automatically cover live browser subrequests. Start the pilot with reviewed public origins and no uploads or submissions.

## Delivery and measurement

1. **Instrument and label the failures.** Preserve compact IDs and reason codes for every exclusion locally. Sample 20 records from each of the two largest unknown buckets and a random control sample from the rest. Two reviewers label eligibility using the same profile and employer text. Separate parsing failures, incomplete candidate evidence and genuinely unsuitable jobs. Preserve the factual approval gate.
2. **Improve recall and freshness.** Enrich promising incomplete rows once from the employer page, then re-score. Keep unresolved rows in a durable review queue. Add bounded pagination, cache facets, and test restart between pages, duplicate pages, rate limits and changed listings. Add the Ashby provider and regional Lever support behind the existing provider interface.
3. **Reduce model input.** Deduplicate, filter, extract and rank locally. Give Codex a small list of IDs, evidence excerpts and exceptions; request full text only for a selected role. Cache sanitized observations by canonical requisition and content hash, with expiry for availability. Avoid re-reading old campaign logs or replaying the candidate profile on each discovery turn.
4. **Pilot Browse against the existing inspector.** Replay the same public static, JS-rendered, closed, restricted and geographically ambiguous pages with each path. Keep inputs, model, time window and candidate policy identical. Compare reachable postings, correct eligibility decisions, distinct actionable roles, fetch count, browser calls, latency, and input/output tokens per correctly identified fresh role. Record direct token usage when available; label serialized byte counts as a proxy when unavailable. Report zero-yield runs separately because cost per success is undefined. Promote the fallback only if it recovers additional verified leads at acceptable cost without lowering eligibility precision or crossing the privacy boundary.

Validation for this audit: batch workflow, checkpoint, Freehire provider and browser workflow suites yielded 49 passed and two skipped. Both skips require optional Playwright and sandboxed Chromium. Tests establish current behavior. Browser pairing, live integration and a before/after token benchmark remain untested.

## First implementation checkpoint

New catalogue batches now read up to three pages per query, interleaving queries and checkpointing each completed page. Use `--limit` for page size and `--pages` (1–10) for the budget. Resume retains completed pages, and older checkpoints retain their original single-page scope. Repeated page contents and short pages stop that query. Facets are reused during one batch invocation. The catalogue accepts `--work-mode remote`; verify eligible countries separately.

The private batch folder contains per-page exclusion files and the full uncertain-lead queue. The summary shows at most five uncertain leads. Inspect another slice with `uv run career batch uncertain RUN_ID --offset 5 --limit 5`. For incomplete catalogue rows, `--enrich` bounds additional public posting reads per page (default two). CareerKit re-scores recovered requirements only when the canonical posting URL and normalized title match. Unresolved rows retain their review status. These budgets limit discovery reads and model-facing output; they do not measure actual token savings.

Example: `uv run career batch search --query "AI Engineer" --query "Backend Engineer" --country IN --work-mode remote --limit 30 --pages 3 --enrich 2`.

Named board searches now accept `--provider ashby` and `--provider lever-eu` in both `jobs search` and `batch search`. Ashby imports only explicitly listed roles. EU Lever uses its regional public endpoint and regional fallback posting URLs. Remote arrangement is stored separately from the office location.
