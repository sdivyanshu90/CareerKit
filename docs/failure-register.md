# Failure register and repair plan

Audit date: 2026-11-02. Baseline: `6b37202`. This is the complete **currently known**
register from the live benchmark, independent review and follow-up targeted audit;
it is not a claim that every possible defect has been discovered. No real candidate
content is included here. The initial audit changed no production behavior; subsequent
repairs are recorded below. F10/F11 and the reproduced F12/F13 cases are fixed; broader extraction (F04) remains open.

Evidence sources:
- [25-posting benchmark](live-job-benchmark.md): measured results and public source index.
- Private `~/.local/share/careerkit-benchmarks/live-2026-11-02/`: immutable collected
  snapshots, `run1/results.json`, `run1/cli-checks.json`, drafts and independent-review.md.
- [Executable reproductions](../tests/test_known_failures.py): fictional inputs with
  strict expected failures. A fixed behavior produces an XPASS failure until its
  marker is removed, preventing a fix from disappearing unnoticed.
- [Earlier acceptance audit](acceptance-audit.md): previously repaired failures and
  the limits of the original smoke/unit tests. Later findings below qualify that audit.

Priority: **P1** = repair before recommending real application readiness; **P2** =
quality/reliability repair; **P3** = coverage or scope limitation. “Confirmed” means
observed in the saved corpus or reproduced; “inspection” is not an executed failure.

## Confirmed application failures

### F01 · P1 · Scores collapse on natural-language requirements — OPEN

Evidence: all 25 scores are zero; 224 partial matches and 331 gap rows. Reproduce
with `test_semantically_supported_requirement_receives_some_credit`: approved Python
service work versus “Experience building Python services” gets no credit.
Cause: `matching.requirement_rows` awards points only for exact whole-phrase matches;
partial evidence earns zero. Unknown dimensions also earn zero.

Fix steps: (1) introduce versioned requirement components with original source spans;
(2) store reviewed evidence mappings for skill, tenure, proficiency and qualifications
separately; (3) compute bounded partial credit deterministically from those mappings;
(4) expose both coverage and uncertainty without treating missing information as a
verified mismatch. Do not give full credit for one shared technology in a long clause.
Acceptance: supported clauses earn justified credit, absent tenure stays unverified,
negated evidence earns none, saved mappings reproduce scores, and independent review
finds meaningful differentiation on all 25 snapshots. Higher scores alone are not success.

### F02 · P1 · Resume selection does not tailor to the role — OPEN

Evidence: one resume body across all 25; every package selects all 27 facts.
Reproduce: `test_default_selection_responds_to_distinct_requirements` compares Python
and SQL roles using the same profile. `applications.draft` sorts all approved facts
but does not select a relevant subset; sentence matching leaves ordering unchanged.

Fix: use F01 mappings to rank achievements by requirement coverage; select a bounded
set with explicit inclusion/exclusion reasons; automatically retain approved parent
context; preserve chronology and truthful qualifiers. Allow user override and length
budget. Acceptance: role-specific selections emphasize different relevant evidence,
not cosmetic reordering, with no unsupported facts or omitted parent context.

### F03 · P1 · Letter repeats a heading and identical achievements — OPEN

Evidence: all 25 letter evidence bodies identical. First claim is a bare employer
heading, repeated as context on following claims. Inspect `run1/drafts/*/package.json`.
Cause: first four sorted facts include context-only records.

Fix: distinguish context from achievement facts; exclude context-only facts as standalone
letter claims; use F01/F02 coverage and limit repeated context. Add reviewed, grounded
paraphrase support only after exact text-to-evidence mapping is available.
Acceptance: each letter explains role-specific relevance, retains source qualifiers,
and passes independent grammar/repetition/grounding review. Wrapper changes do not count.

### F04 · P1 · Responsibility/qualification sections incomplete or mixed — OPEN

Evidence: independent review found 12/25 postings without responsibilities, duties
classified as requirements, and policies classified as skills. Repair in `6b37202`
increased nonempty requirements from 2/25 to 25/25; **not** proven correct extraction.

Fix: preserve HTML heading/list/paragraph structure and source offsets; segment sections
before classifying them; retain an unknown category; require review for ambiguous
boundaries. Track extraction version and source hash. Acceptance: annotate all 25
privately, compare both omissions and false inclusions per section, and add fictional
regressions reproducing every structural error. Resolve F12/F13 rather than expanding
heading aliases indefinitely.

### F05 · P1 · Geography contradictions are not surfaced — OPEN

Evidence: Turing DevOps listing says Global Remote; body says Brazil. Raw body is saved
but normalized location uses the listing label. Reproduce by comparing that job's
`location` and `description` in the private manifest snapshot.

Fix: retain metadata and body location claims separately, flag conflicts, and leave
eligibility unknown until resolved. Separate remote arrangement from eligible countries,
relocation and work authorization. Acceptance: conflicting locations generate a visible
warning and cannot satisfy a hard location rule without candidate/source review.

### F06 · P1 · Tenure, degree and domain eligibility not evaluated structurally — OPEN

Evidence: independent per-role review identifies 6–8+ year, graduate-degree and specific
industry qualifications that the engine handles only as text gaps. Seniority points
compare preference labels, not demonstrated responsibility or qualifying experience.

Fix: represent each qualification and candidate-approved evidence explicitly; support
unknown, met and unmet states. Compute duration from confirmed structured dates without
summing overlapping jobs or treating academic time as professional tenure. Keep
must-have eligibility separate from weighted fit. Acceptance: fictional overlap,
degree-alternative and domain-tenure cases plus per-role review of the live sample;
never equate adjacent security work with enterprise DLP or JavaScript with Java.

### F07 · P2 · Document hierarchy and semantic QA are insufficient — OPEN

Evidence: independent review and representative rendering show employer/project headings
and achievements use the same bullets. Valid PDF text does not prove persuasive writing
or good grouping. Only one first page was visually inspected in this live run.

Fix: render typed employment/project headings, dates and child achievements distinctly;
keep groups together where practical. Add representative multi-page raster reviews
and human semantic checklist outcomes separate from deterministic pass/fail.
Acceptance: inspect all distinct layouts and page breaks, retain ATS text and evidence
links, and report factual/semantic/visual checks separately.

## Additional failures reproduced in this audit

### F08 · P1 · Negated dealbreaker causes false rejection — OPEN

Repro: `test_negated_dealbreaker_is_not_a_positive_conflict`; excluded phrase “on-call”
plus “no on-call duties” creates a dealbreaker. Cause: raw substring matching in
`matching.evaluate` ignores negation. Fix: use typed constraints and reviewed polarity;
ambiguous wording must yield uncertainty rather than a hard veto. Acceptance: “no
on-call” does not reject, “on-call required” does, and ambiguous/quoted cases remain
unverified. Do not reuse the simplistic skill-negation filter as a complete parser.

### F09 · P1 · Generic words create irrelevant partial evidence — OPEN

Repro: `test_generic_experience_word_is_not_skill_evidence`; “Experience baking bread”
is partial evidence for operating Kubernetes because “Experience” matches.
Cause: any shared whitespace token longer than three characters qualifies.
Fix: replace generic token overlap with F01 reviewed requirement components; normalize
punctuation and aliases conservatively. Acceptance: unrelated evidence has no link,
qualified technical evidence links to the exact supported component, and common verbs
alone never establish partial relevance. Repair before giving partial matches score credit.

### F10 · P1 · Changed preferences leave evaluation/review stale — FIXED (2026-11-02)

Repro: `test_review_invalidates_stale_evaluation_after_constraint_change`; draft an
onsite job, then set a hard remote preference. Review still passes against the old
profile snapshot. Cause: current-profile checks compare selected facts/name but not
preferences. Export relies on this review; old approval may therefore remain usable
with a stale evaluation (review defect executed; export consequence inferred from code).

Implemented: compare the current full profile with the saved package profile, excluding
only revision number and import diagnostics. New tests verify preference/evidence changes
block old review, reapproval and export; bookkeeping-only changes remain valid.

Original repair plan: define a versioned dependency hash including preference/evidence/matching inputs;
compare current inputs before review, approval and export. Preserve old package history,
request reevaluation, and require approval of the resulting exact new package.
Acceptance: changing hard constraints, weights/mappings or relevant profile inputs
invalidates stale evaluation/approval; irrelevant metadata changes have documented policy.

### F11 · P1 · Reimport silently ignores changed live posting — FIXED (2026-11-02)

Repro: `test_reimport_exposes_changed_posting`; import a URL requiring Python, then the
same URL with Java. `Store.save_job` returns old body without a change warning.
Cause: fingerprint dedup returns the existing record and discards new source content.

Implemented: schema v3 stores immutable posting revisions, including a snapshot of
existing jobs during migration. Reimporting materially changed content updates the same
opportunity and records an event/revision; prior packages keep their original snapshot
and fail current-posting review/export. `career jobs history JOB_ID` exposes revisions.
Unchanged URL aliases and retrieval-time-only changes do not create new revisions.
Corrections also retain revisions. Tests cover migration, dedup, CLI history, restart,
backup/restore and stale export. A copied 25-job live DB migrated without changing any
package snapshot; original benchmark remains untouched. Reimport replaces prior manually
corrected fields with newly imported fields: review the history before regenerating.
Unchanged retrieval attempts are not individually journaled in this version.

Original repair plan: distinguish same opportunity from same revision; compare normalized content hash,
record retrievals and revisions, expose changed requirements and review differences.
Invalidate stale evaluations/approvals when a new revision is accepted. Acceptance:
unchanged imports dedup, changed imports warn/offer refresh, old packages retain source
snapshots and distinct location postings remain distinct opportunities.

### F12 · P1 · Explicit optional qualification becomes mandatory — REPRODUCED CASES FIXED

Repair: explicit optional variants remain optional; mixed or parenthetical scope becomes
an explicit review warning with original text preserved. Additional regressions and
25-posting comparison are in [parser repair checkpoint](parser-repair-checkpoint.md).
This is conservative rule-based handling, not general language entailment.

Original repro: `test_explicit_optional_qualification_not_promoted_to_required`; under
Requirements, “Python is preferred, not required” stays required. Cause: heading-only
classification ignores sentence polarity. Fix: store modal qualifiers and source spans;
classify explicit optional language separately, uncertain language as unresolved.
Acceptance: optional, alternative, negated and mandatory formulations survive parsing
without changing their meaning; do not split alternatives into multiple mandatory skills.

### F13 · P1 · Policy prose leaks into preferred skills — REPRODUCED CASES FIXED

Repair: conservative prose boundaries plus explicit policy recognition remove the
reproduced contamination. Live comparison retained all baseline responsibilities and
corrected two policy paragraphs. Generic section classification remains F04 work;
see [parser repair checkpoint](parser-repair-checkpoint.md) for caught regressions.

Original repro: `test_policy_paragraph_not_classified_as_preferred_skill`; a long equal-opportunity
paragraph after “Nice to have” is captured as a preference. Also observed by the live
review. Cause: the new long-paragraph continuation heuristic has no reliable boundary.
Fix: address F04 structural segmentation, classify policy blocks separately, and expose
uncertain continuations. Acceptance: policies neither earn points nor appear as skill
gaps; multiline legitimate requirements remain intact. A broad phrase blacklist alone
is insufficient.

## Inspection findings and verification gaps (not reproduced defects)

| ID / priority | Limitation and evidence | Fix steps and acceptance |
| --- | --- | --- |
| F14 / P2 | Snapshot harness is not resumable: existing output is mutated before backup rejects an existing filename; saved old jobs may hide parser changes. Source inspection of `tools/benchmark_snapshots.py`. | Fail before mutation on nonempty output, then add run IDs, stage checkpoints and hashes. Interrupt/restart tests must neither mix versions nor overwrite baseline. Until fixed always use a fresh output directory. |
| F15 / P2 | Harness counts any `ValueError` from export as an approval-guard success; an unrelated failure could inflate that metric. Source inspection. | Use a typed approval-required error and test exact reason; inject renderer/storage errors and require those to be failures. Existing run was unapproved, but this general assertion is too weak. |
| F16 / P2 | Database backup does not archive original imported files or PDF export binaries. Documented DB-only scope, not a demonstrated restore corruption. | Add optional manifest/hash-verified artifact archive with safe restore paths; restore offline and verify all archived binaries. Keep DB backup semantics explicit. |
| F17 / P2 | `GreenhouseProvider.search` fetches whole content payload within a 12 MB limit; larger employer boards may still fail. The ceiling was raised from 2 MB on 2026-12-24 after public boards around 2.2–9.4 MB exceeded the former cap. Title-first index lookup remains available for targeted reads. | Fetch metadata then selected posting details with bounded requests/cache/backoff; retain fictional acceptance and rejection tests at the new boundary. |
| F18 / P3 | Interview output is a grounded scaffold, not sourced company research or a recorded mock interview. | Add source/date/type-separated research notes and opt-in conversation records; verify no invented company facts or STAR outcomes. |
| F19 / P3 | Windows/macOS, IDE acceptance, complex-script shaping and all live PDF pages not tested here. | Execute platform and locale matrix with representative fictional fixtures; attach actual results, not inferred portability claims. |
| F20 / P2 | Benchmark contains 25 opportunities but only six boards, related role/location variants and many senior roles; retrieval proves presence at that time, not continued vacancy or candidate eligibility. | Extend a stratified role/region/seniority sample, record inclusion reasons and recheck source availability separately from frozen regression snapshots. Never substitute a changed corpus for the baseline silently. |

## Repair sequence and release gates

1. F10/F11: stale inputs and revision tracking. Protect current correctness first.
2. F04/F12/F13/F05: source structure, modality and geography. Matching cannot rescue bad inputs.
3. F01/F06/F08/F09: typed requirements/constraints and reviewed evidence mappings.
4. F02/F03/F07: meaningful selection, letters and presentation.
5. F14/F15: trustworthy resumable benchmark harness, then remaining coverage work.

For each issue: add/extend its red test → implement the smallest coherent fix → remove
its strict xfail marker → run affected tests and full checks → rerun saved snapshots in
a **fresh** private run directory → independent relevance/grounding review → append
measured before/after results → commit. Do not approve or submit candidate applications
as part of testing. Fictional regression data stays in Git; real evidence stays private.

## Reproduce and resume

```bash
uv sync --locked
uv run pytest tests/test_known_failures.py -q -rx
# Intentionally exposes the remaining four failing acceptance assertions:
uv run pytest tests/test_known_failures.py --runxfail -q
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

`--runxfail` should fail until remaining repairs land. Current checkpoint:
192 passed, **4 expected failures**. The original audit recorded 161 passes and eight
expected failures; F10/F11/F12/F13 markers have been removed and regressions added.
Known-failure tests cover F01, F02 and F08–F13; fixed cases now run normally.
Other entries explicitly identify their evidence strength.

Resume from this document and [PROGRESS.md](PROGRESS.md), then `git status --short`
and `git log -3 --oneline`. Baseline private `run1` must remain unchanged. Use a new
private run directory for future `tools/benchmark_snapshots.py` execution, and retain
the exact source commit, algorithm version, source/profile hashes, findings and test
output with each run. No network refetch is needed to reproduce the frozen defects.

## December 2026 browser and discovery failure register

These cases concern discovery and the handoff to a candidate-operated job board. A blank-form inspection can establish whether a field exists. Only a receipt for the intended opening establishes an application outcome. The descriptions below use fictional values. The operator retains any original evidence in private storage.

| ID | Evidence and failure | How to reproduce locally | Proposed repair and acceptance test |
| --- | --- | --- | --- |
| F21 · P1 | An index advertised an opening after its employer URL returned 404 or redirected to a general board. Another employer page still displayed the description alongside an expired status. | Serve a search result linking to a 404. Repeat with a 200 redirect to the board root and a 200 detail page with a disabled, expired Apply control. | At handoff recheck the employer's requisition identity, title, open status and application action. Park closed or ambiguous records and continue to a new eligible opening. Preserve the earlier retrieval time. |
| F22 · P1 | A role appeared in the public listing. The live browser could not associate exactly one visible Apply link with its card. Hydration, a responsive duplicate and selector scoping are possible causes. The cause on the live site is unresolved. | Render a role heading and Apply button. Replace the button after rendering. Add a second card with an identical Apply label for a different role. | Resolve the visible card and destination together after rendering. Verify the selected role in the application form. Zero or multiple matches must stop before attaching the file. The unrelated card must receive zero actions. |
| F23 · P1 | A file picker may disappear after selection. This mechanism was reproduced offline. A missing file input alone establishes neither an upload failure nor a completed application. | Replace an HTML file input in its change handler with a filename badge. Select a fictional PDF and check both the vanished input and visible badge. Repeat with an upload error instead of the badge. | Scope progress and completion to the attachment field. Verify the reviewed filename and the portal's completed-upload state. Persist the transfer attempt before selection on boards that upload immediately. On ambiguous outcomes park without a second upload. |
| F24 · P1 | Formatted phone text can differ from the approved value while representing the same number. An offline fixture reproduced failure of a raw-string comparison. | Call a formatter on a fictional number. Compare the formatted value, then repeat after changing a digit and after changing the country prefix. | Validate the complete normalized dial code and number against the approved country and phone field configuration. Compare extensions when present. Accept punctuation changes and reject truncation, changed country codes and changed digits. |
| F25 · P0 | A public application form presented a required human-verification control. A hidden integration element on a different board was insufficient to establish that a user challenge was visible. | Display an explicit challenge with a disabled continue button. In another fixture include a hidden challenge container and an actionable normal button. | Pause for the human or park at an actual challenge. Preserve the session and record its state. A hidden integration alone must not count as a failed application. No challenge solving, automatic retries or duplicate verification requests. |
| F26 · P0 | A successful HTTP status can accompany validation failure or a generic response. The offline reproduction returned HTTP 200 with an explicit failure payload. Counts require independent application evidence. | Return HTTP 200 with a validation-error payload. Repeat with a 200 response for a file upload, a success message present before the action, and a new acknowledgement of the intended application. | Bind post-action acknowledgement to employer, opening and attempt. Inspect the relevant submission response or confirmation destination when available. The first three fixtures must leave the applied count unchanged. Count a verified acknowledgement once, including after restart. |
| F27 · P1 | Blank employer forms required candidate-specific facts that could not be recovered from a generic package, including current employer, a numerical salary interval or a personal response. | Create a form requiring lower and upper annual amounts, currency and current employer. Supply a fictional profile with only current salary or a negotiable expectation. | Inspect required fields before choosing the PDF. Save unresolved fields privately and ask only for those facts. A confirmed scalar must not silently become two salary bounds. Continue to other eligible openings while awaiting an answer. |
| F28 · P0 | A guest uploader exposed separate file visibility and recruitment choices. A disconnected browser verified that selecting a fictional file exposed a per-file Private control. That check does not establish server retention or confidentiality. | Select a synthetic file in an offline duplicate of the uploader. Independently toggle the Private flag and a future-contact checkbox. Repeat with the privacy control absent or a returned public file path. | Bind approval to the exact employer, package, purposes and any required consents. Confirm file privacy before transfer when the package requires it. Check the uploaded attachment reference when available. Stop on contradictory evidence and retain only the private checkpoint. |

Eight isolated Chromium checks exercised the primary mechanism in each row using mocked responses and browser-local markup. The additional negative cases and restart assertions above remain acceptance criteria. No employer endpoint was contacted during those checks. Existing receipt, checkpoint and discovery tests remain in the regular suite. [Browser workflow](browser.md) · [Operating rules](operating-rules.md)

### F29 · FreeHire search saved unusable posting URLs (fixed)

**Reproduce.** Search the public catalogue for a junior backend role. When its
public response contains an empty `url`, a `public_slug` and an `apply_url`, older
versions stored the slug itself as the posting URL. The link could not open and a
batch could discard a real opening during its HTTPS check.

**Repair.** CareerKit uses the public listing URL for a valid slug, preserves a
provider-supplied application redirect separately, and displays both values.
The ordinary discovery path performs no request to the application redirect.
Existing job IDs and archived revisions survive a re-import.

**Verify.** Run `uv run pytest tests/test_freehire_provider.py`. The fictional
cases cover a bare slug, an on-platform application, an external posting with
its own application URL, a mismatched redirect, unsafe addresses and a saved
job already marked applied. A live search on December 1 returned absolute
links for all 100 results. [Provider contract](https://freehire.me/docs/api)
