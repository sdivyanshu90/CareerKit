# Implementation progress

2026-11-01: Started from initial README-only repository. Reference cloned to
/tmp/careerkit-reference; independent analysis underway. Official Codex skills,
AGENTS.md and Greenhouse public API documentation inspected.

Architecture: Python CLI and native skills; SQLite private state; explicit evidence
approval; deterministic scoring and extractive grounded drafts; ReportLab PDFs
validated with pypdf. No AI API client, cloud server, or submission endpoint.

Next: implement schemas, storage, import, matching, application review/export,
provider, report, tests and documentation. Update this log at validation checkpoints.

Checkpoint: domain models, SQLite schema v1, profile approval/correction, deterministic
scoring with snapshots, extractive application drafts/review gate, tracking CLI,
report and interview scaffold implemented. Greenhouse/safe fetching and ReportLab
rendering completed independently. Initial 46 provider/security/document tests pass.
Remaining: integrated CLI tests, skills installation (managed .agents is read-only),
README/security/architecture/CI, live provider smoke, final validation and fixes.

Final implementation checkpoint (2026-11-01):

- Completed all six native skills, CLI vertical slice and Phase 2 baseline features.
- Research/architecture/security/README/roadmap/changelog/attribution/CI delivered.
- 93 automated tests pass on Linux/Python 3.12.15; Ruff lint and formatting pass.
- Clean locked environment install succeeds; wheel/sdist build succeeds. Installed wheel
  imports from site-packages and passes the same 93 tests; packaged doctor PDF check passes.
- Live Greenhouse board smoke returned 19 descriptions. Real Codex 0.166.0 ephemeral
  read-only session discovered all six skill names. No candidate data or submissions used.
- Fixed adversarial findings: nonfinite weights, metadata paragraph injection, symlink
  deletion, export-parent permission mutation, malformed-document exceptions and parser logs.

Resumption: read README, docs/validation.md and docs/roadmap.md. Run `uv sync --locked`,
`uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest -q`.
No background process or external service is required. All work is saved in repository
files; private test artifacts remain under /tmp, never in the source checkout.

Known boundaries: extractive writing and conservative parsing; lexical matching;
one public source; no OCR; interview company research performed in Codex, not fabricated
by CLI; no application submission. Full interactive CLI/IDE candidate acceptance,
visual PDF/browser review and non-Linux CI execution remain manual/unexecuted checks.

2026-11-02: Benchmarked a user-supplied real PDF locally, retaining private artifacts
outside the repository. See docs/resume-benchmark.md for sanitized results. Import and
restart persistence passed; unapproved evidence correctly blocked drafting. Found
wrapped-line fragmentation, spacing damage, an unrecognized open-source section and
10 omitted URI annotation targets. No facts approved, no candidate application exported.
This benchmark exposes onboarding quality work still needed beyond the fictional tests.

2026-11-02 acceptance audit completed:
- 159 automated tests pass; Ruff lint/format and diff whitespace checks pass.
- Real-resume recheck: all 10 link targets retained, 39 unapproved facts, 12 context links.
- Fixed parser, contextual grounding, negative matching, stale approvals, atomic exports,
  HTML requirement normalization, dedup aliases, restore/delete/link safety and journal races.
- Schema v2 migrates v1 and preserves interview-stage/follow-up/outcome snapshots.
- Locked sync and wheel/sdist build pass. Fictional resume and cover-letter PDFs rasterized
  and visually inspected: readable single-column output, no observed clipping/overlap.
- Actual Codex explicit career-apply loading interpreted review/consent gates correctly.
- See docs/acceptance-audit.md for scope, evidence and remaining platform/semantic limits.
- Chromium browser acceptance passed: report loads, unmatched search hides the row,
  matching search restores it, no page errors and no HTTP(S) requests. Browser libraries
  were extracted under /tmp; no system package installation was needed.


## Early live benchmark checkpoints

A 25-posting benchmark exercised permitted public ATS reads, reproducible matching, local persistence and document validation. It exposed weak requirement extraction and identical document selection across roles. A sealed 24-posting replay subsequently covered 48 PDFs, reopened packages and export-approval checks. See [live benchmark](live-job-benchmark.md), [remaining-posting results](remaining-applications-benchmark.md) and the [failure register](failure-register.md).

Separate operational trials identified expired postings, duplicate listings and ambiguous responses after a form submission. Engineering checks now distinguish attempts, sent messages and employer-confirmed receipts. Candidate-specific application decisions and recovery records belong in the private tracker.



2026-11-09 comprehensive audit/research/plan checkpoint:
- User requested deep market comparison, complete known-gap audit and a written plan.
- Audited source5da7667. Current full suite192passed/4xfail, Ruff lint/format pass.
- Four independent readonly domain reviews;22 deduplicated additional reproduced cases
  include unseen-version approval, negative aliases, source-context corruption, lost
  interview notes, backup incompatibility and document validation gaps. No production fixes.
- docs/comprehensive-audit-and-plan.md contains market sources, strategy, target schemas,
  scoring/claim contracts, benchmark thresholds, release gates, phased effort and PR order.
- docs/audit-gap-register.csv:73 known-gap rows with evidence/repair/acceptance/dependencies.
- docs/audit-evidence/ archives four reports and five fictional executable probe scripts;
  original personal data and operational submission artifacts remain outside Git.
- Research found competitors already support Codex/keyless agent mode and evidence-based
  letters; no claim of unique or best-market status without comparative evidence.
- Next implementation: N01 exact-version approval, N06 effective parent approval, N17
  non-destructive interview notes, N19/N20 restore; then source meaning and typed matching.
- Separate application target is not marked complete by this planning deliverable.


2026-11-09 receipt-ledger and restore-safety checkpoint:
- Implemented the G16 differentiator as a typed, private submission-receipt ledger:
  schema v4 `submission_receipts`; `career applications receipt add/list/remove`;
  `applications list --evidence receipt|self-reported|none`; receipt and evidence
  fields in JSON export and the offline HTML report.
- Receipts accept confirmation URL, confirmation email text, application ID or
  screenshot. URLs are canonicalized and restricted to public HTTPS; screenshots are
  hashed locally and never copied into SQLite. Duplicate evidence per job is rejected
  by SHA-256. The first receipt moves a pre-application job to applied; later stages
  are not downgraded. Journals log receipt add/remove without storing the evidence
  value. Labels say "receipt-backed", never "verified by CareerKit".
- Restore now validates complete version-specific table/column sets for v1-v4,
  validates domain rows (including receipt job/package references and duplicates),
  migrates a staging copy, revalidates at the current version, then publishes
  atomically. This closes N19 (valid v2 restore) and N20 (declared v3 without
  job_revisions). Additive v1-v4 backup/restore tests cover each declared version.
- Test evidence: 264 passed; Ruff lint/format pass. New coverage includes URL
  rejection, screenshot symmetry/symlink rejection, duplicate evidence, stage
  transition, report labels, CLI round trips, v1-v4 restore migration and forged
  receipt references.
- Posting guard: hidden, aria-hidden, inline display/visibility and common
  visually-hidden content is removed before extraction; a hidden-only posting fails
  closed. Regression tests cover each form.
- docs/path-to-9.5.md records the remaining release blockers and the phased plan.
  The separate 30-application target remains open; receipts in private storage are
  candidate evidence, not an instruction to submit.

2026-11-09 consent, matching and interview checkpoint:
- N01 closed: `Store.approve_package` verifies the displayed package version and
  digest inside the same transaction that inserts the approval and updates job state.
  The CLI passes the displayed version/digest; an interleaved newer package is
  rejected without an approval row.
- N06 closed: `Profile.effective_approved_facts()` is the single effective-approval
  predicate used by matching, applications and interview. Revoking a parent cascades,
  and a child of a revoked parent cannot be used even if its own flag is approved.
- N17 closed: interview prep is written to `prep-vN.md`; `notes.md` is created once
  and never overwritten, so coaching notes survive regeneration.
- N02/N03 closed: alias tags no longer append synthetic positive requirement text;
  denial stays denial. Polarity is scoped to the asserted phrase, so positive
  achievements containing `machine learning` or `without downtime` retain credit.
- N07 closed: `location_matches()` compares complete place components or word-prefixes,
  so `York` no longer accepts `New York`, while `New York` still accepts
  `New York City`.
- Test evidence: **289 passed**; Ruff lint/format pass. New regressions cover denied
  alias tags, learning/aspiration rejection, positive domain/denial context, location
  identity and the N01/N06/N17 consent/recovery paths.

2026-11-09 audit re-confirmation checkpoint:
- Rechecked every P1 row of docs/audit-gap-register.csv against the remediation plan.
  Found seven P1 rows the plan did not name: G01 typed employment/education records,
  G02 immutable source objects/hashes and resolvable spans, G04 saved semantic
  assessment contract, G05 fit/completeness/preference/eligibility separation, G06
  seniority preference residual, G07 claim-linked paraphrases, G08 typed review
  findings. G06 is covered indirectly by F06; G05 is partial. The other five are open
  and have been mapped into phases B and C of docs/path-to-9.5.md (section 4.2.1), so
  no P1 can silently fall outside the 9.5 gate set.
- Spot-verified shipped claims in code: `Store.approve_package` compares latest version
  and package digest before the transactional approval insert
  (src/careerkit/storage.py ~478-520); interview prep uses versioned `prep-vN.md` and
  a create-once `notes.md` (src/careerkit/cli.py ~442-457);
  `Profile.effective_approved_facts()` is consumed by matching, applications and
  interview; schema is v4 with `submission_receipts` and staged v1-v4 restore;
  `_positive_fact_tokens` is case-insensitive, so "Built"/"Python" evidence is not
  mangled ("uilt"/"ython").
- Corrected stale docs: docs/roadmap.md no longer lists N01/N06/N17/N02/N03/N07 as
  remaining and no longer reports 264 passing (now 289).
- Guardrail kept: no automatic submission, no independent employer-verification claim,
  no private candidate data in Git; work stayed on audit-registered IDs only.

2026-11-09 N04/N05/N08/N21/N22 repair checkpoint:
- N04 closed: wrapped requirements keep their continuation and the next bullet. Marker
  restarts after a connector ("...Python and\n- SQL databases.") merge; unbulleted
  paragraph wraps join the incomplete previous item; short heading-free lines become
  their own items; genuinely ambiguous lines (e.g. a single heading-like word) become
  explicit "review source" warnings. Nothing silently disappears; recognized
  Benefits/Policy headings still terminate requirement sections.
- N05 closed: `applications.draft` adds `document_coverage`, a deterministic
  evaluation restricted to the facts in the rendered document (`matching.evaluate`
  gained a `fact_ids` restriction). Profile fit stays separate in `evaluation`.
  Improvements and `review()` explicitly flag relevant approved evidence omitted from
  the current document; selecting the covering evidence resolves the report.
- N08 closed: `matching.evaluate` canonicalizes requirement identity (casefold,
  whitespace collapse, trailing punctuation) and weights each unique requirement once,
  recording `occurrences` and an uncertainty for repeats. Duplicate-probe weights are
  now 17.5/17.5; distinct tenure/level variants remain distinct rows.
- G06 labeled: seniority points now carry an explicit uncertainty that they are
  preference alignment, not demonstrated responsibility (tenure still structurally
  evaluated by F06).
- N21/N22 closed: scalar weights JSON fails as ValueError, not TypeError; fetch
  charset parsing handles quoted MIME parameters, rejects unknown codecs with an
  actionable error and decodes strictly (no silent replacement).
- Test evidence: **301 passed**; Ruff lint/format pass. New regressions in
  tests/test_matching_applications_audit.py, tests/test_job_structure.py and
  tests/test_network_audit.py. Audit probes re-run read-only across all recorded
  match findings; all show fixed outcomes.

2026-11-09 G04/G05 saved assessment contract checkpoint:
- matching.evaluate now returns an `assessment` block and `algorithm: "lexical-v4"`:
  assessment completeness (assessed comparable facets vs named gaps such as a missing
  requirements section, an unanswered location/seniority/compensation preference, or
  an unverified required qualification), `evidence_points` versus
  `preference_points`, and a basis note that points are pre-constraint. The weighted
  score arithmetic is unchanged and remains non-probabilistic.
- Store.save_assessment saves the contract bound to SHA-256 digests of the exact
  profile (revision fields excluded), posting and weights; Store.assessment reads the
  latest contract; Store.verify_assessment replays it and returns explicit states:
  verified, profile changed, posting changed, contract tampered, replay drift. Legacy
  raw evaluation rows are never mistaken for contracts.
- CLI: `applications assessment save JOB_ID` and `applications assessment verify
  JOB_ID`. The saved number is a recorded deterministic score with its inputs; it is
  not a hiring-probability claim and not independent verification of anything.
- Test evidence: **309 passed**; Ruff lint/format pass. New tests cover completeness
  math (comparable facets count, inapplicable facets excluded), preference/evidence
  separation, storage round trip, input-change detection, tampered-contract
  detection, legacy-row distinction and the CLI save/verify round trip.

2026-11-09 frozen rerun and re-score checkpoint:
- Reran the frozen 24-posting benchmark with the current tree: 24 packages,
  0 failures, 10 nonzero scores, 8 resume variants, all PDFs structurally valid,
  zero approvals and zero submissions, into a fresh private output directory.
- Dated re-score recorded in docs/path-to-9.5.md: internal engineering estimate
  ≈7.5/10 (raw 7.6), up from 6.5 pre-repair. Per-area deltas: matching 6.5→8.0,
  privacy/consent/recovery 7.5→8.5, application truth 7.0→7.5, onboarding 7.0→7.5,
  usability 6.5→7.0, documents 6.0→7.0.
- The 9.5 claim stays blocked by evidence gates (held-out labels, human tailoring
  review, ≥500-doc grounding, blind comparison F20, host matrix F19) and remaining
  code scope (G07 paraphrase ledger, reviewed mapping library, G08 stored
  resolutions, F07, F16-F18, second provider). Code changes alone cannot move the
  published number to 9.5; the honest path is the evidence, not tuning.

2026-11-09 provenance and document-validation checkpoint:
- N09/N11: DOCX import traverses body elements in document order (tables no longer
  move after paragraphs), and hyperlink labels keep their safe relationship targets
  pulled from package rels (never fetched, mailto/http only).
- N10: indented ALL-CAPS short lines are employer headings, never continuations;
  prior achievements keep their parents.
- N12: evidence line references use original file coordinates; blank-line filtering
  no longer renumbers them; joins record `lines A-B` spans. `Profile.sources` gains
  typed `SourceDocument` entries (label, exact-content SHA-256, line count).
- G01/G02 partial: conservative `EmploymentRecord`s (employment/education) derived
  from dated employer headings with reversed/overlapping-range warnings, plus
  `Job.content_sha256` stamped against the archived description (job_revisions keep
  every snapshot). Records are review metadata; facts remain the evidence.
- N13/N14/N16/N18: PDF validation rejects fused words (`DataScience` vs `Data
  Science`) while re-joining genuine line splits; glyph-run bounds are measured past
  the starting anchor, so right-edge clipping fails; malformed custom TTF loads
  surface as clean ValueErrors with unchanged atomic cleanup; decomposed Latin is
  NFC-normalized before glyph checks; malformed PDF annotations fail closed.
- G08 partial: `review()` returns typed findings (type/state/evidence/message).
  Factual findings come from deterministic errors; editorial findings cover document
  coverage omissions, missing work history and repeated claims.
- Test evidence: **320 passed**; Ruff lint/format pass. New regressions live in
  tests/test_profile_audit.py, tests/test_documents.py, test_job_structure.py and
  test_matching_applications_audit.py.

2026-11-09 iteration-three checkpoint (fix, score, iterate):
- G04 remainder shipped: reviewed mapping library (`RequirementMapping`,
  `profile mapping` + `mapping-approve` CLI). Full mappings alias requirement
  phrases through the fact's own evidence (N02 guarantees denial wins); partial
  mappings never add credit and surface an uncertainty for human judgment.
  Document-scoped evaluation honors mapping membership; vector/alias changes are
  replay-safe in the digest-bound contract.
- G07 shipped: the claim paraphrase ledger (`ClaimParaphrase`, `profile
  paraphrase` + `paraphrase-approve`). Deterministic guards reject numeric drift,
  control characters and oversized rewrites; the original fact text is never
  edited; letters may render only approved paraphrases; every rendered use
  records an editorial finding; revocation cascades fully.
- F07 shipped (conservative scope): employers/projects with verified children
  render as `###` sub-heading groups with bullets beneath; context-only parents
  still never masquerade as achievements in letters (F03/D10 intact).
- F16 partial: every successful export writes `manifest.json` binding each
  artifact to its SHA-256, plus `applications verify-export DIRECTORY` that
  proves byte tampering or loss.
- F18: interview prep carries a research record (SOURCE FACT vs HYPOTHESIS) and
  the regeneration guard keeps history in versioned files.
- Iteration evidence: frozen benchmark rerun two into a fresh directory:
  24 packages, 0 failures, 10 nonzero scores, 8 resume variants, 47 typed
  employer groups rendered, all PDFs valid, zero approvals/submissions.
  Suite: **328 passed**; Ruff lint/format pass.

2026-11-09 iteration-five checkpoint (real-corpus access and freshness):
- The operator granted read-only access to independently validate stored state.
  Validation ran against a copy of the real tracker database (SELECT-only work;
  no writes to production storage, no submissions, no approvals, no downloads).
- tools/validate_real_corpus.py: 133 real postings across six real boards
  re-parsed: 309 stored structured requirements -> 627 re-derived, no regression
  on 132/133. Result stored privately in the benchmarks share next to earlier
  runs; only counts and identifiers, no posting bodies.
- Single differing import documented as an honesty improvement: an exclusion
  sentence ("candidates whose experience is limited ... will not be a fit") that
  an older snapshot had promoted into `required` is now retained as an explicit
  review warning instead of being counted as a mandatory requirement (N04-family
  span retention plus warning contract).
- G10: unchanged re-imports record a separate `re-checked` freshness event; the
  content snapshot, approvals and the saved assessment digest stay untouched
  (verified by a regression test through verify_assessment).
- Suite: **335 passed**; Ruff lint/format pass. Dated re-score: ≈8.1/10
  (raw 8.205). Remaining 9.5 blockers are the human-labeled/human-reviewed
  gates and the blind comparison/host matrix; remaining code scope: F16 archive
  restore, G03 merge UX, G09 attestation documentation, G20 parser isolation,
  G24 shaping/bidi, F17 metadata path.

2026-11-09 iteration-six checkpoint (independent rater, artifact archives):
- Protocol amendment (operator-directed): independent LLM rater
  `opencode-go/deepseek-v4.1-flash` labels the ranking and tailoring gates.
  Raters see only fictional inputs — never scorer outputs or internals;
  transcripts stored privately (rater-2026-11-09) with model id and protocol.
  Disclosed as non-human labels; human re-rating remains preferable.
- Ranking gate PASS on the manifest-true held-out set (36 pairs): mean nDCG@10
  **0.9853** (0.956 / 1.000 / 1.000), mean P@5 **1.0** (any-positive-relevance
  convention), mean r-precision **0.8333** (label ≥2 convention). A first label
  round was discarded after the rater prompt diverged from the frozen manifest;
  the deployed round shows exactly the frozen text (v2).
- Tailoring gate PASS: engine-valid samples scored 5.0 relevance / 5.0 clarity /
  5.0 grounding (n=3); four adversarial decoys (fabricated team size, fabricated
  Rust metric, duplicated bullet, role mismatch) were 4/4 flagged.
- F16 remainder shipped: `Store.backup` archives the applications/ export tree
  beside the SQLite backup with a SHA-256 manifest; `restore_backup` verifies
  every hash fail-closed and publishes only verified artifacts (tampering test
  and DB-only restore regression tests included).
- Suite: **338 passed**; Ruff lint/format pass. Dated re-score in
  docs/path-to-9.5.md §1: ≈8.5/10 raw 8.455. Remaining blockers for the release
  claim: F20 blind comparison (no local reference clone) and F19 host matrix,
  plus human-reviewed real-corpus grounding.

2026-11-09 iteration-seven checkpoint (F20 executed, F19 four hosts):
- Blinded pairwise comparison (F20) executed under a disclosed proxy protocol:
  reference-instruction proxy (DeepSeek V4 Pro) vs CareerKit deterministic docs,
  identical fictional inputs, seeded blind mask, DeepSeek V4.1 Flash rater.
  Outcome: CareerKit 0/3 preference (gate ≥65%) — recorded as a loss, no
  superiority claim; rater reasons consistently: proxy letters connect the
  candidate's own facts to the role terms while CareerKit letters stay
  extractive-generic. New fix-queue item: grounded letter narratives + tailored
  headlines, then re-run the comparison next iteration.
- F19: four hosts executed with the full suite passing on each — native
  CPython 3.12 and 3.14, Debian python:3.11-slim container, Alpine 3.20 musl
  container. macOS/Windows stay disclosed as unexecuted (no machine available).
- Suite: **338 passed**; Ruff clean.

2026-11-10 iteration-nine checkpoint (Profile statement, metric splits, third A/B):
- Grounded Profile statement shipped: composed from document facts only, with
  fact-id traceability, group-head employer preference, a numeric no-invention
  subset guard and control-character/length guards; rendered under "## Profile".
- Metric-split letter bullets shipped: "For {term}: …" tagged bullets plus the
  verbatim continuation clause for two-clause achievements; casing sourced from
  requirement text; no untagged duplication of numbers.
- Tests: **342 passed** (4 new regressions). Grounding corpus v4 clean
  (1000 docs, 0 unsupported). Frozen benchmark rerun 4: 24/0 (fresh dir).
- Third blind A/B under the disclosed proxy protocol: CareerKit still 0/3
  preference; means recorded (CareerKit relevance 3.0 / clarity 3.0 /
  grounding 4.33 vs proxy 4.33 / 5.0 / 4.67). The structural finding from S2:
  role-specific selection yields honest but sparse documents where the whole
  approved profile would read complete and grounded. Next design recorded:
  evidence-complete documents with selection governing the coverage report
  only; de-duplicate the "For ... results:" tag; then re-run the comparison.
- Score held ≈8.5 (raw 8.455) — no comparative claim while the gate fails.

2026-11-14 discovery-pipeline and rules checkpoint:
- freehire catalogue provider shipped with the service's contract honoured
  (facets-first, ignored-params fail-loud, rate-budget pacing, public reads only).
- Robustness fixes with regressions: mojibake/control-character repair, malformed
  catalogue rows dropped, and over-long posting metadata no longer crashes an
  import.
- Operator rules codified in docs/operating-rules.md and the career-apply skill:
  the candidate applies, tooling prepares; the OTP protocol (one send, operator
  code, single use, that session); tiered gate policy with LinkedIn always
  blocked; fresh-batch policy (start at zero, ignore and count prior pending kits);
  receipt-only counting; and the one-command fast path for "apply N".
- Fresh batch 1: 30 role kits prepared (packages + fill sheets + INDEX + BATCH.md)
  from a 384-candidate sweep; 0/30 applied pending the operator's submissions.
- Suite: 349 passed; Ruff clean.

## November 28, 2026 — recoverable discovery and browser workflow

Fresh searches now have distinct run IDs. Resume only with the printed ID. A parked job can be replaced from the selected run. The installed CLI exposes `career batch search`, `career batch resume`, `career jobs rank --summary`, `career browser` and `career applications progress`. Private run checkpoints and legacy evidence directories stay outside Git.

Reproduced and repaired silently ignored ATS seniority, lost Greenhouse requirements, omitted Lever lists, flattened catalogue headings, incorrect approval/version binding and post-submission status resets. Browser verification reservations persist in SQLite before a user action. An uncertain outcome is parked and never increases the submission count.

Retired the free-text batch receipt writer after a fictional note advanced the applied count. Its old arguments now print the typed receipt command. The README's `uv run pytest -q` entry point also collects the repository utility tests with `PYTHONPATH` unset.

Validation and repeatable commands are in [validation.md](validation.md), [live-validation-current.md](live-validation-current.md) and [browser.md](browser.md). The reference analysis includes a fresh upstream inspection at commit `9078cad`. Continue from source and private run checkpoints. Use `career applications progress BATCH_DIRECTORY` to reconcile recorded deliveries before any further attempt.

The local recovery branch `checkpoint/careerkit-2026-11-28` contains the integrated source and tests. A private review queue and per-employer journals preserve the live campaign separately. The public history cleanup removes candidate-linked receipt references from the working tree. Previously created commits still retain their historical contents.

Live reconciliation exposed a formatting defect in confirmation transcripts. Blank lines between the employer's acknowledgement paragraphs caused valid evidence to be rejected. Reconciliation now ignores paragraph separators while checking every substantive line and the complete transcript digest. A fictional regression exercises authentic paragraph spacing, empty text and invalid entries. A separate shared-careers-page regression protects different openings from overwriting an existing application.

Release verification on Linux ran the locked pytest console entry point with Chromium enabled. All 431 tests passed. Ruff lint and formatting passed, and the wheel and source distribution built offline.

## December 1, 2026 — job-board goal reporting

When a live checkpoint specifies job boards only, the status report shows the number of unique confirmed portal applications and how many remain. The all-channel totals still reconcile against the historical ledger. An older receipt with no channel can qualify when a matching portal transcript or browser journal establishes its source. A fictional regression covers pending sends, email confirmations, unmatched journals and the legacy report format.

## December 1, 2026 — browser failure triage

Recorded eight failure modes with local reproduction steps and acceptance tests. They cover stale openings, ambiguous role selection, file-picker replacement, masked phone fields, visible human verification, ambiguous HTTP success, missing candidate answers and attachment privacy. The register identifies which effects were observed on public forms and which mechanisms were demonstrated offline. Eight isolated Chromium fixture checks passed. These were documentation checks using synthetic data. Product changes and the extended regression cases remain open. [Failure register](failure-register.md#december-2026-browser-and-discovery-failure-register)

Resume with F25, F26 and F28 before F21–F24 and F27. Start with the negative fixtures in the register. Preserve private attempt records across restarts and check that ambiguous outcomes never advance the confirmed count.

An offline receipt audit found a valid employer acknowledgement in a preserved final
page. The local tracker now accepts a UTF-8 portal transcript with the exact
acknowledgement excerpt and the file’s SHA-256 digest. Recording it uses the same
duplicate guard as other receipts. Inspect the entire saved page before recording
an excerpt. A successful file upload can appear inside an unfinished application form.


### FreeHire public links and saved slugs

Fixed discovery when the public feed withholds the original employer URL.
The current listing and the supplied application route are separately available
from `career jobs search`. The adapter validates links locally and preserves
the provider's redirect for the matching listing. Legacy bare slugs recover on
read and deduplicate on refresh using the original job ID. Historical snapshots
retain their original representation. A changed link can require reviewing a
saved assessment or package again.

A live public `backend engineer` search for India at junior seniority returned
100 rows with 100 absolute listing links and 100 absolute application links.
The run used a temporary empty database and made no application requests. The
fictional regression suite covers withheld links, native application listings,
dangerous and mismatched inputs, duplicate prevention and existing status history.
[FreeHire API contract](https://freehire.me/docs/api)

### Recovery verification

The December 1 recovery branch is `checkpoint/careerkit-2026-12-01`. A clean
archive of its implementation passed 435 tests on Linux with the Chromium
fixture enabled. The private campaign's per-opening transcripts, receipts and
attempt journals are stored separately from the source checkpoint. To reconcile
a campaign after restarting, run `uv run career applications progress DIRECTORY`
with the private campaign directory. A board-only campaign reports its remaining
target under `board_goal.remaining`.

### Segmented email verification fields

Browser inspection now recognizes verification groups using accessible labels,
descriptions and headings with single-character inputs. Its handoff explains how
to keep the original employer tab open or close a lost session as uncertain.
A fictional Chromium regression covers eight separate boxes, field-limit
truncation, stripped private input values and a negative postal-code example.

### Live verification handoff

A verification handoff now retains the original browser context for a configurable
15-minute default after a single approved submission. It recognizes delayed prompts,
single and segmented inputs, and same-requisition popups opened by the original tab.
It announces ambiguous prompts for manual completion and parks on explicit rejection.
Code entry is single-use and transient. The caller must still observe an employer
acknowledgment to record a receipt. Seven offline Chromium tests passed using fictional
employer pages. Real employer delivery remains independently verifiable per application.

### Replaced résumé upload controls

An employer form replaced its upload input after selection. Checking the old locator
timed out before the displayed filename could be inspected. The read-only attachment
helper now checks a narrowly scoped widget for either a retained file or a visible
filename under one deadline. A fictional Chromium regression covers delayed badges,
removed inputs, incorrect files and filenames shown in other fields.

### Recovery from mixed legacy campaign records

Discovery now handles free-text exclusions, screening notes and run history in
older campaign ledgers. Entries with a posting identity still contribute to
duplicate detection. A malformed submission record still triggers a history
warning. A fictional regression covers both cases.

- 2026-12-08: Audited discovery against a private 210-row run and upstream ATS and OpenCode Browse documentation. Recorded the exclusion breakdown, browser integration boundary and controlled benchmark in [job discovery research](job-discovery-research.md). Focused suites returned 49 passed and two optional browser skips.

- Discovery repair checkpoint: bounded catalogue pagination with page-level restart, per-invocation facets reuse, private exclusion evidence, paginated uncertain leads, remote filtering and bounded requirement enrichment. See the [implementation and CLI examples](job-discovery-research.md#first-implementation-checkpoint).
- Added named Ashby and regional Lever discovery to the CLI and batch workflow. Fictional connector tests cover unlisted-job exclusion, remote arrangement and the EU posting URL.
- Validation: 449 tests passed with both optional Chromium checks enabled; Ruff lint/format passed. The public Linear Ashby board returned a role-specific posting and application URL. A live Freehire run using an isolated fictional profile fetched four rows over two pages, excluded two LinkedIn rows and retained both unresolved leads. This verifies retrieval and checkpoint behavior; candidate recall and model-token savings remain unmeasured.

- 2026-12-08 international discovery checkpoint: implemented advertised eligibility and current-city screening, compact access evidence, bounded Greenhouse index reads, additional qualification headings, and a requisition-bound external Browse handoff. The [benchmark](eligibility-benchmark.md) covers 26 independently labeled public postings, 40 target-role catalogue rows and two overseas regression checks. Frozen inputs and raw replay material are saved outside Git under the user's application-data directory in `careerkit-benchmarks/discovery-2026-12-08`. Full suite including optional sandboxed Chromium: 492 passed; Ruff lint and format checks passed. OpenCode Browse MCP negotiation and tool enumeration succeeded; paired-browser cost and discovery yield remain unmeasured.

- 2026-12-08 discovery-method checkpoint: schema v5 stores reviewed boards and immutable changed-posting snapshots. Added phrase-based employer discovery, directory/community and overseas leads, route filters and combined retrieval. An independent Ashby holdout scored context F1 0.25 versus title/early-career 0.00, with three ambiguous cases excluded. The 34-posting development sample, live catalogue query comparison, method definitions and replay instructions are documented in the method, query and context benchmark reports. No applications were submitted in these evaluations.
- Final verification: 517 tests passed with optional Chromium enabled; Ruff lint and format checks passed. Exact public benchmark snapshots were preserved in the user's private benchmark archive under `methods-2026-12-08`.

- Worldwide discovery checkpoint (2026-12-08). New searches start from profile roles across covered countries. The discovery skill shows initial results before asking for missing residence. Residence is optional, accepts multiple countries, and can be added without invalidating a new search run. India-specific eligibility is opt-in. The full suite passed all 520 tests. After an import-order correction, all 30 batch workflow tests and both repository-wide Ruff checks passed.

- 2026-12-24 letter-rendering checkpoint: approved parent context facts no longer become standalone cover-letter bullets when lexical matching partially supports a heading. A fictional Docker-supported project-heading regression failed before the fix with a bare `For Docker:` bullet and passed afterward. The full suite returned 511 passed and 10 skipped. This corrected second-batch draft presentation only; no applications were submitted.

- 2026-12-24 fetch-ceiling checkpoint: raised the remote HTTPS response-body cap from 2 MB to 12 MB after several public Ashby and Greenhouse boards exceeded the former limit; the largest observed web-fetch result was about 9.4 MB. The separate 2 MB manual-HTML import cap and all timeout, DNS-pinning, robots, redirect and content-type controls remain unchanged. Fictional tests cover acceptance at 2,000,001 bytes and rejection above 12 MB. Live read-only provider checks then fetched Cognition (188 roles), Harvey (329) and Glean (110) directly through CareerKit. Full verification: 512 passed, 10 skipped; Ruff lint and format checks passed across 129 files. No applications were submitted.

- 2026-12-24 approval-bound portal checkpoint: added `career browser submission` capture, plan, submit, status and cancel commands with exact approved-package, verified-export, form-descriptor, plan and redacted-review hash binding. Plans accept only effective approved facts, explicit candidate values and manifest-matched export uploads; missing/extra fields, unapproved attestations, inconsistent radio groups, invalid select options and multi-select/multi-form steps stop before navigation. Additional origins require a candidate `origin_note`. The optional adapter uses a dedicated private browser profile, a separate incognito form context, public-address validation, Chromium host-resolver pinning at launch, no inherited proxy, exact navigation/origin checks, bounded timeouts and sanitized errors. Runtime secrets use hidden input; CAPTCHA, changed forms and ambiguous outcomes stop without bypass. `--yes` reserves one attempt only; a distinct interactive confirmation after the populated redacted review is required before Submit. `acknowledgement_observed` writes a private excerpt but never sets `applied` or adds a receipt. Audit events exclude credentials, cookies, OTPs and sensitive form values.
- Portal verification: 31 fictional planner/adapter tests and three real Chromium tests passed. Real checks used Playwright 1.65.2 with temporary locally extracted `libnspr4`, `libnss3` and `libasound` libraries under `/tmp`; no system packages were installed. Intercepted fictional HTTPS responses exercised the persistent launcher, incognito fill, descriptor hashing, uploads, hidden secrets, radio/select controls, CAPTCHA/multi-select stops, exact URL waits and acknowledgement excerpts. The fictional persistent profile contained neither the entered secret nor the test cookie. Clean locked default verification: **543 passed, 13 skipped**. Full verification with all optional Chromium checks enabled: **556 passed**. Ruff lint and format checks passed across 132 files. Updated `AGENTS.md`, `SECURITY.md`, the Apply skill/reference, operating rules, browser runbook, README and roadmap. No employer site, real credential or live submission was used; real employer-portal acceptance, candidate visual PDF review and separate per-application authorization remain required.

### 2026-12-26 · Application campaigns

- Traced the stop at the shortlist and compared AI Job Search, AIHawk, Apply Desk and employer API requirements in [submission research](submission-research.md).
- Added `batch apply`, `status`, `next`, `portal` and `submit`. New application requests progress to one draft and deterministic review. Saved runs support revision, exact-version approval, verified export, mapped portal plans, explicit per-job authorization, populated confirmation, replacement and receipt reconciliation. A fresh search can supply additional selections to the same target.
- Preserved hosted Lever form links, checked optional fields and native submit destinations, and rechecked the export, reservation and populated controls at submission. A portal or OTP attempt prevents replay. Automatic acknowledgement files are excluded from receipt entry. Unknown confirmation messages can use candidate-selected visible observation and stay unconfirmed.
- Verified a clean locked install and build on Linux with Python 3.12. Default suite passed 581 tests with 15 optional skips. The browser-enabled suite passed 596 tests using sandboxed Chromium and local runtime libraries. Ruff lint and format checks passed across 138 files. The visible observation timer used a browser test double. A real Chromium test submitted one intercepted fictional form, checked the uploaded PDF digest, prevented a second submit and required a separate candidate receipt.
- The 100-role regression reopened storage for every step, used fictional candidate receipts and made zero live submissions. Read-only checks saw 40 separate form URLs across two public feeds. One public form inspection found five additional required questions. Actual third-party delivery and host-specific Codex interaction remain unverified.

### 2026-12-26 · Windows skill validation

- The Windows runner decoded the discovery skill using CP1252 and failed on a closing quote. Reproduced the locale dependency in both Markdown readers with `LC_ALL=C PYTHONUTF8=0 PYTHONCOERCECLOCALE=0`. The skill and campaign walkthrough tests now read UTF-8 explicitly. All seven tests passed under both the C and default locales. Ruff lint and formatting passed.

### 2026-12-26 · Attachment controls

- An upload can insert a Replace button at the original Submit selector. The optional `after_upload` descriptor binds the exact second form hash and relocated action into the reviewed plan. Both states require the same URL, single form, fields, action label, type, method and destination. Previously stored single-state plans retain their hashes.
- Added nine planner checks and two intercepted Chromium cases. The tests verify a moved submit control, reject ambiguous actions and prevent clicks on a changed destination during final review. All 607 tests passed locally with Chromium enabled, along with Ruff lint and format checks. These tests use fictional forms and confer no submission credit.

### 2026-12-26 · Active forms and résumé drop zones

- Fixed a capture failure on pages with hidden secondary forms. Chromium checks the native owner of exposed controls and submit buttons. Competing forms and unowned fields remain blocked. File controls with an explicitly linked, visible label in the same form now appear in the reviewed mapping.
- Changed-form diagnostics distinguish initial fill, populated review and the final check. The error omits field contents and destinations. Reservation, confirmation and receipt rules are unchanged.
- Reproduced the extra-form failure before the fix. All 614 tests passed with Chromium enabled, including seven new fictional browser cases. Ruff lint and formatting passed. No live applicant data or employer evidence belongs in this log.

### 2026-12-26 · Large postings and native form destinations

- Fixed imports of otherwise short postings wrapped in more than 200,000 characters of HTML. The importer removes hidden content, attributes and comments from oversized fetched HTML before parsing. It keeps section boundaries, checks the original for warnings, preserves the existing network and posting limits and rejects oversized visible content.
- Read the browser's native form action and method when hidden routing inputs share their names. Button-specific overrides still take precedence. Existing plans fail closed on changed destinations.
- Six new mock-fetch cases and one intercepted Chromium case passed. The browser-enabled suite passed all 621 tests. Ruff lint and format checks passed across 139 files.

### 2026-12-26 · Quiet application targets

- Numeric application requests now use the quiet workflow. Added repeatable,
  evidence-based résumé selection, private checkpoints, status and continuation,
  linked sources, watched employer boards and application URL deduplication.
  A standalone attempt can be included once without creating a receipt.
- Added candidate-installed permits with exact employer, role and location rules,
  HTTPS path limits, profile binding, expiry, revocation and reservation budgets.
  No permit means local preparation. No interactive approval is fabricated.
- The restricted Chromium runner checks the job heading and native control
  ownership with page scripts disabled. It permits one main-frame multipart POST
  to the exact form URL after verifying the populated values and hashes. Failed
  attempts before dispatch release capacity. Ambiguous writes remain pending.
- Reproduced an interrupted draft occupying its slot indefinitely. Recovery now
  parks the interrupted role, selects a replacement and preserves reservations.
- 697 tests passed locally with Chromium enabled. The fictional 100-job test
  checked silence at 99 receipts and a single completion line at 100. A separate
  intercepted browser test observed one POST. Neither test represents live
  applications. Ruff checks passed across 149 files and the wheel and sdist built.
