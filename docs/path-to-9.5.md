# Path to 9.5+: gap audit, reference findings and shipping plan

Status: internal engineering assessment, 2026-11-09. This is not a market ranking or
a claim that CareerKit has reached 9.5. It records what is already banked, what still
blocks a 9.5-level release, and the evidence required before making that claim.

## 1. Executive decision

The current comparison stands at:

| Product | Estimated score | Why |
| --- | --- | --- |
| `ai-job-search` | **8.5/10** | Broad Claude workflow, portable discovery support for Codex, detailed documentation and tests. Still instruction-driven tracking with known posting-guard gaps. |
| CareerKit pre-repair | **6.5/10** | Core engine is roughly 7/10; the overall score is capped by open consent, recovery, eligibility and document gaps. |
| Target | **9.5/10** | All P1 gates closed, held-out ranking/document evidence, blind comparative preference, no release-blocking defect, reconciled docs. |

**Updated engineering assessment (2026-11-09, iteration seven): ≈8.5/10 (F20 executed and honestly lost; F19 four-host matrix executed; no comparative claim; score held, not inflated)**
(raw weighted 8.455; seven repair iterations, each verified same-day). This is a
dated internal engineering estimate against this rubric only — not a market
ranking and not yet a 9.5 claim. Same-day evidence base: two frozen benchmark
reruns (24 packages, 0 failures, 47 typed employer groups), a 1000-document
grounding run with **zero unsupported claims and zero review failures**, a
hand-verified ranking-metric harness (P@5/nDCG@10 = 1.0 on a
construction-labeled fictional pool, with the operator-approved independent
LLM rater (DeepSeek V4.1 Flash) passing the ranking gate (mean nDCG@10 0.985,
P@5 1.0, r-precision 0.833 on a 36-pair held-out labeled set) and the tailoring
gate (5.0/5.0/5.0 on engine-valid samples, 4/4 fabricated decoys flagged); a
same-day raster visual review of regenerated documents; a read-only re-parse
validation of **133 real postings** across six real boards with no regression;
and hash-verified artifact archives on backup/restore (F16).

| Area | Weight | Was | Now | What moved / what still caps it |
| --- | ---: | ---: | ---: | --- |
| Application truth/relevance | 25% | 7.0 | 8.9 | Grounding run: 1000 fictional documents, 0 unsupported claims; real-corpus re-parse of 133 postings; tailoring gate passed by the independent rater (5/5/5, decoys 4/4 flagged); receipts, coverage, typed findings, digest-bound assessments, paraphrase ledger. Still capped by a human-reviewed real-corpus grounding pass. |
| Matching/eligibility | 20% | 6.5 | 9.0 | All N-series truth defects closed; dedupe/polarity/fusion; mapping library; ranking gate PASSED on the held-out labeled set — 36 pairs labeled by the independent rater, mean nDCG@10 0.985 and P@5 1.0 with per-profile reporting. Amended protocol (LLM rater, disclosed); human re-rating still preferable. |
| Onboarding/source quality | 15% | 7.0 | 7.7 | Two lawful providers (Greenhouse + Lever) behind one interface; G10 freshness separated from revision; source-order DOCX, hashes, typed records, hidden gate. Cross-process rate scheduling and a deep provider registry remain. |
| Privacy/consent/recovery | 15% | 7.5 | 8.5 | N01/N06/N17/N19/N20 regression-tested; receipts; cascading approvals incl. mappings/paraphrases. Deletion/merge UX and parser isolation remain. |
| Usability/Codex/DX | 15% | 6.5 | 8.0 | Retry-After policy surfaced (G12); rate gate; follow-up queue (G17); artifact archives proven through backup and restore (F16); freshness events (G10); mapping/paraphrase/assessment CLI. Guided-correction UX and packaged-install checks remain. |
| Documents/locale | 10% | 6.0 | 8.0 | Word-boundary, glyph-run bounds, font/annotation hardening, NFC, typed hierarchy groups, **same-day raster visual review** of regenerated documents, artifact manifest proofs. Shaping/bidi and multipage template review remain. |

What still blocks a 9.5 claim, precisely:
1. (Amended gates, closed with disclosure) ranking nDCG@10 0.985 / P@5 1.0 and
   tailoring 5/5/5 were labeled by the independent LLM rater; human re-rating
   remains preferable but is not the blocker.
2. Human-reviewed grounding over the real candidate documents (the machine runs
   cover 1000 fictional documents and 133 re-parsed real postings).
3. **F20 comparative preference: EXECUTED AND LOST — 0/3** under a disclosed
   proxy protocol (reference-instruction proxy by DeepSeek V4 Pro, blind mask,
   DeepSeek V4.1 Flash judge). No comparative-quality claim is allowed; the
   recorded next repair is grounded letter narratives and tailored headlines,
   then re-run.
4. **F19: four real hosts executed (native CPython 3.12 and 3.14, Debian
   3.11-slim container, Alpine 3.20 musl container; 338 tests passing on
   each)** — macOS/Windows and IDE hosts remain unexecuted because no machine
   is available; complexity/script checks ran in-suite on all four hosts.
Remaining code scope that still strengthens the estimate: grounded letter
narratives and tailored headlines (new, evidence-driven), G03 reimport merge/diff
UX, G09 attestation boundary documentation, G20 parser isolation, G24
shaping/bidi, F17 oversized-board metadata path.

Since this scoring, N01, N06, N17, N02, N03 and N07 have closed and their probes
are now regression tests. The headline number is not re-claimed until the remaining
gates have evidence; section 3 records the current checkpoint.

A single feature cannot move 6.5 to 9.5. The receipt ledger shipped here is the
differentiator that the reference genuinely lacks, but it only closes part of the
truth/tracking area. The remaining move requires closing the consent race, the
effective-approval hole, interview overwrite, eligibility/polarity errors, document
truth checks and the blind-comparison gate.

## 2. What 9.5 means here

The audit plan already defines an internal, evidence-based rubric. Do not publish a
false decimal score; use the rubric to decide whether the release claim is allowed.

| Area | Weight | Current estimate | What 9.5 requires |
| --- | ---: | ---: | --- |
| Application truth/relevance | 25% | 7.0 | Receipt-backed vs self-reported is now explicit; package coverage must match each rendered document, and outcomes must stay honest. |
| Matching/eligibility | 20% | 6.5 | Polarity, duplicate requirements, wrapped requirements, location identity and unresolved eligibility are handled without silent credit. |
| Onboarding/source quality | 15% | 7.0 | Ordered DOCX blocks, safe links, source spans, hidden-content guard and a lawful second provider path. |
| Privacy/consent/recovery | 15% | 7.5 | No unseen-version approval, no effective-approval leak, no lost notes, validated v1-v4 restore, no duplicate external sends. |
| Usability/Codex/DX | 15% | 6.5 | Batch ranking, outcome/follow-up loop, clear errors, packaged install and host/platform acceptance. |
| Documents/locale | 10% | 6.0 | Word-boundary and glyph-bounds validation, visual/raster review, ATS text extraction check and representative scripts. |

The weighted estimate is about 6.7; it rounds to 6.5 because open consent/recovery
defects are release-blocking rather than ordinary feature gaps. **9.5 is a gate
statement, not an arithmetic average.** It means every gate in section 8 has attached
evidence and no known P1 defect remains.

## 3. Work already banked

Implemented in the current working tree and covered by tests:

| ID | Repair |
| --- | --- |
| F01 | Requirement-aware matching replaces whole-sentence collapse; supported evidence earns bounded, reproducible credit. |
| F02 | Role-specific selection improves precision instead of retaining every approved fact by default. |
| F03 | Achievement-aware, grounded letter planning reduces reused context and repeated evidence. |
| F04 | Requirement/classification structure is retained with unresolved spans instead of silently dropping clauses. |
| F05 | Location and arrangement claims are separated, so contradictions stay visible. |
| F06 | Tenure/degree/seniority are evaluated structurally; preference is not treated as evidence. |
| F08 | Negated dealbreakers are scoped; a negative mention no longer vetoes a job by itself. |
| F09 | Reviewed technical components replace generic token overlap for partial matches. |
| F14/F15 | Benchmark harness fails before mutating output and distinguishes approval guards from unrelated export errors. |
| G16 | Typed submission-receipt ledger with hash dedupe and receipt-backed vs self-reported labels (this change). |
| N19/N20 | Restore accepts validated v1-v4 backups, migrates a staging copy, revalidates and publishes atomically; missing tables are rejected. |
| N01 | Approval binds the displayed package version and digest inside one transaction; an interleaved newer package cannot be approved unseen. |
| N06 | One effective-approval predicate is shared by matching, drafting and interview; revoking a parent cascades and orphan approvals are unusable. |
| N17 | Interview prep is versioned as `prep-vN.md`; `notes.md` is created once and never overwritten by regeneration. |
| N02/N03 | Alias tags never synthesize positive text; polarity is scoped to the asserted phrase, so `machine learning` and `without downtime` do not suppress valid evidence. |
| N07 | Location eligibility matches complete place components or word-prefixes, never arbitrary substrings (`York` no longer accepts `New York`). |
| N04 | Wrapped requirements keep their continuation and the next bullet, including marker restarts and unbulleted paragraphs; unresolved lines become explicit review records, never silent drops. |
| N05 | `document_coverage` evaluates each draft with only the facts in the rendered document; profile fit stays separate, and review explicitly flags relevant approved evidence omitted from the package. |
| N08 | Repeated identical requirements are canonicalized and weighted once with occurrence counts; distinct variants stay distinct. |
| N21/N22 | Scalar weights JSON fails as validation, and declared MIME charsets (quoted or not) decode strictly or fail closed. |
| G04/G05 | Saved digest-bound assessment contract: deterministic result bound to profile/posting/weights SHA-256s, replay-verifiable, with `assessment` completeness gaps, `evidence_points` vs `preference_points` separation and honest staleness labels. |
| N09/N10/N11 | DOCX body is traversed in import order (tables never move after paragraphs); indented ALL-CAPS headings are never merged as wraps; hyperlink labels keep their safe relationship targets (extracted from package rels, never fetched). |
| N12 | Evidence line references use original file coordinates even across blank-line filtering, and joined continuations record `lines A-B` spans into the archived source. |
| G01/G02 | Conservative typed `EmploymentRecord`s (employment/education with date validation and overlap warnings) plus `SourceDocument` hashes (exact content SHA-256 + line count) on imports, and `Job.content_sha256` stamped against the archived description with revision snapshots. |
| N13/N14/N16/N18 | PDF word-boundary validation rejects fusion (`DataScience` vs `Data Science`) while re-joining genuine line splits; glyph-run bounds are measured past the anchor so right-edge clipping fails; font loading errors become actionable ValueErrors with atomic cleanup; decomposed Latin is NFC-normalized; malformed PDF annotations fail closed without crashing. |
| G08 | `review()` emits typed findings (`type` = factual/editorial, `state`, `evidence`, `message`) so deterministic results are separated from human editorial review. |
| Posting guard | Hidden, `aria-hidden`, `display:none`, `visibility:hidden`, `sr-only` and similar off-screen content is removed before extraction; hidden-only postings fail closed. |

Validation at this checkpoint: **320 tests passed**, Ruff lint and format pass, and the
fresh 25-posting benchmark (pre-receipt) produced 25 packages, 0 failures, 9 nonzero
scores, 7 resume variants, 24 distinct letter bodies and 0 submissions.

## 4. Remaining gap audit

### 4.1 Release-blocking consent and recovery

| ID | Gap | Why it blocks 9.5 | Required evidence |
| --- | --- | --- | --- |
| N01 | Closed at this checkpoint. | Approval binds the displayed version/digest transactionally. | Interleaving test rejects a newer unseen package. |
| N06 | Closed at this checkpoint. | Effective-approval predicate shared by ranking, drafting and interview. | Revoked ancestor removes descendant validity everywhere; regression test. |
| N17 | Closed at this checkpoint. | Generated prep is versioned; user notes are never overwritten. | Note-preservation and versioning tests. |
| N19/N20 | Closed at this checkpoint. | Restore is now fail-closed and version-complete. | v1-v4 restore tests, forged-reference rejection, atomic publish checks. |

All release-blocking consent and recovery defects in this table are now closed. Richer
drafting and batch workflow work can proceed without reopening the approval boundary.

### 4.2 Truth-critical matching and eligibility

| ID | Gap | Required repair |
| --- | --- | --- |
| N02 | Closed at this checkpoint. | Alias tags resolve to original fact text; denial remains denial. |
| N03 | Closed at this checkpoint. | Polarity is scoped to the asserted phrase; positive achievements survive. |
| N05 | Closed at this checkpoint. | Each rendered document is scored against its own claim IDs; omissions are flagged for deliberate review. |
| N07 | Closed at this checkpoint. | Structured place components and word-prefixes; no substring eligibility. |
| N04 | Closed at this checkpoint. | Continuations, marker restarts and unbulleted paragraphs survive; unclassified lines become explicit review records. |
| N08 | Closed at this checkpoint. | Canonical requirement identity dedupes repeats before weighting; distinct variants stay distinct. |

These are correctness defects, not presentation issues. A 9.5 claim is impossible while
a resume can report coverage that the displayed document does not contain. The N/F
rows in this table are closed with regressions; the saved assessment contract (G04/G05)
remains the open item in this group.

### 4.2.1 P1 coverage reconciliation (2026-11-09 re-confirmation, updated 2026-11-09)

A second pass re-checked every P1 row of `audit-gap-register.csv` (25 P1 rows in all)
against this plan. Seven P1 rows — all in the G series — were absent from the earlier
remediation list. They are now mapped to phases so the plan actually reaches the
section 8 gates; none of them are new scope — they were in the register all along, and
finishing without them would cap the release below 9.5.

| P1 row | Gap | Status | Where it lands |
| --- | --- | --- | --- |
| G01 | Employment/education are prose facts, not typed records | Partial (2026-11-09): conservative typed `EmploymentRecord`s with date/overlap validation at import; full reviewed chronology stays open | Remaining in Phase C (PR3/PR4) |
| G02 | No immutable source object/hash and resolvable claim spans | Partial (2026-11-09): `SourceDocument` hashes, `Job.content_sha256` with revision snapshots, original-coordinate line spans; claim-level spans inside rendered documents stay open | Remaining in Phase C |
| G04 | No saved semantic assessment/mapping contract | Partially closed: saved digest-bound, replay-verifiable contract with `applications assessment save/verify`. Candidate-reviewed typed mapping library (partial support, level, rationale) remains open for Phase C. |
| G05 | Fit, completeness, preference and eligibility still conflated | Partially closed: completeness gaps, evidence vs preference point separation and explicit unknowns are recorded per assessment; uncertainty/disclaimers unchanged. |
| G06 | Seniority preference is utility, not demonstrated responsibility | Closed (2026-11-09): seniority points are labeled preference alignment and never satisfy tenure evaluation | F06 covers qualification; labeling shipped |
| G07 | Paraphrases still edit historical source facts | Open | Phase C (claim-linked paraphrase ledger, PR7/PR8) |
| G08 | Review findings are strings, not typed findings | Partial (2026-11-09): typed findings (type/state/evidence/message) in deterministic review results; separately stored editorial resolutions stay open | Remaining in Phase C (PR8) |

Reasoning for including them: gate "Meaning" requires claims to resolve to source
spans (G02, N12), gate "Tailoring/Grounding" requires reviewable claim mappings and
paraphrases (G04, G07, G08), and gate "Ranking" requires typed records to score
chronology (G01). Shipping only the N/F defects would leave these gates unevidenced.

### 4.3 Extraction and provenance

| ID | Gap | Required repair |
| --- | --- | --- |
| N09 | DOCX tables move after all paragraphs, changing experience into education. | Traverse body blocks in source order. |
| N10 | Indented employer headings merge into prior achievements. | Source-aware segmentation; ambiguity is reviewed, not attributed silently. |
| N11 | DOCX hyperlink labels survive but destinations disappear. | Extract safe relationship targets without fetching. |
| N12 | Evidence line references are wrong after blank-line filtering. | Preserve original coordinates and joined spans against an archived source revision. |

Also shipped: a hidden-content gate. The reference has open posting-guard issues
(#766 hidden `href`/`src`, #785 hidden text reaching cleaned output, #798 empty input
reported clean). CareerKit now removes `hidden`, `aria-hidden="true"`,
`display:none`, `visibility:hidden` and common visually-hidden classes before
extraction, and a hidden-only posting fails as empty rather than becoming a clean
posting. Adversarial tests cover each form. Hidden URLs are never fetched because
posting HTML is not a link-following path, but revisit this when any provider starts
extracting links.

### 4.4 Documents and locale

| ID | Gap | Required repair |
| --- | --- | --- |
| N13 | “DataScience” passes an expected “Data Science” check. | Preserve token/word boundaries while allowing justified wrapping. |
| N14 | Right-edge glyph clipping passes anchor-only validation. | Check span/glyph bounds and margins; add raster review. |
| N15 | Malformed custom TTF raises an uncaught font exception. | Normalize font errors, preserve atomic cleanup and actionable CLI errors. |
| N16 | Decomposed Latin names fail despite composed equivalents. | NFC presentation normalization before glyph checks. |
| N18 | Malformed PDF annotation raises an uncaught `AttributeError`. | Validate annotation/action types; controlled fallback; no code execution. |
| F07 | Employer and achievement hierarchy is weak in rendered documents. | Typed groups and reviewed multipage templates that preserve context and reading order. |

Add two explicit release checks: **visual raster review** of representative multipage
A4/Letter documents, and **ATS text extraction** of the exported PDF (complete text,
reading order, no changed words). Text-layer validation alone is not evidence that a
human sees a correct document.

### 4.5 Workflow breadth

| Gap | Required repair |
| --- | --- |
| Batch ranking is missing or manual. | A batch command that evaluates a filtered set, preserves per-job inputs and reports the same deterministic evidence. |
| One public provider. | A documented, lawful second ATS connector; no auth bypass or anti-bot evasion. |
| Outcome/follow-up loop is thin. | Record rejected/interview/offer/no-response with dates, notes and next actions; preserve receipt evidence separately from testimony. |
| F16 artifact recovery. | Optional manifest archive for original/export binaries with hashes and staged restore. |
| F17 oversized boards. | Metadata listing then selected detail requests; keep fetch limits and test oversized employer boards. |
| F18 interview research records. | Source-fact versus hypothesis model; version STAR stories and mock feedback without invention. |

The receipt ledger deliberately stops short of an outcome workflow. It records evidence
that an attempt reached an employer; it does not decide that an interview happened or
that an application was rejected. That distinction should remain explicit.

### 4.6 Evidence, docs and release operations

- **Blind comparative evidence (F20):** at least a documented pairwise review against
  the reference on held-out postings/profiles, with uncertainty. If the result is
  inconclusive, do not claim superiority.
- **Docs drift:** README, architecture, validation, roadmap, failure register and
  progress log must agree on schema version, commands, test counts and limitations.
- **F19 host matrix:** execute the supported Python/OS/host combinations; do not infer
  from CI YAML. Record actual versions and failures.
- **Release gate report:** one page that maps every claim to a test, benchmark or
  manual review artifact. No claim without evidence.

## 5. Reference audit and the real gap

`ai-job-search` is strong where CareerKit was weak: a broad set of Codex slash commands,
a mature document workflow and extensive operational documentation. The audit did not
find a receipt/evidence model anywhere in it.

What `/outcome` does:

- writes progress and final results to `job_search_tracker.csv` and a per-application
  `outcome.md`;
- treats the user's memory as the record;
- feeds later setup/calibration from that memory;
- has no evidence hash, no duplicate-evidence rule, no distinction between an
  application the user says they sent and one with an employer acknowledgment.

That is a genuine product gap, not a cosmetic difference. A tracker that cannot
distinguish “I think I applied” from “the employer sent a confirmation” cannot answer
the question a job seeker actually asks: **which applications are real, and which need
follow-up or resubmission?**

The reference also has open posting-guard issues (#766, #785, #798) and a historically
instruction-driven state model. Those are useful warnings, not proof that CareerKit is
ahead: our hidden-content gate still needs the tests described in section 4.3.

### Chosen differentiator: G16 typed submission receipt and attempt ledger

Shipped behavior:

| Capability | Behavior |
| --- | --- |
| Typed evidence | `confirmation_url`, `confirmation_email`, `application_id`, `screenshot`. |
| Channel | `portal`, `email`, `ats`, `other`. |
| URL safety | Public HTTPS only; credentials, localhost/private hosts and non-443 ports rejected; fragment removed. |
| File safety | Screenshot must be a regular non-symlink file under 20 MiB; only label and SHA-256 are stored, never the bytes. |
| Dedupe | Unique `(job_id, sha256)` prevents recording the same evidence twice. |
| Honest state | First receipt moves discovered/shortlisted/drafting/ready to applied; later stages are not downgraded. |
| Audit trail | Add/remove journal events include kind/channel but never the receipt value. |
| Reporting | JSON export and HTML report label `receipt`, `self-reported` or `none`. |
| Restore | Complete v1-v4 schema validation, staged migration and revalidation before publish. |
| Boundary | No URL fetch, no mailbox access, no submission, no independent verification claim. |

This is the right differentiator because it strengthens the product's core promise
(truthful, evidence-grounded workflow) without adding an unsafe auto-submit feature. It
also creates the foundation for follow-up and outcome workflows without conflating
evidence with testimony.

## 6. What was validated for this change

- 328 tests pass.
- Iteration batch (2026-11-09): reviewed requirement mapping library (full earns
  evidence through the fact's own text, partial never earns credit and surfaces an
  uncertainty; denial still wins), guard-checked claim paraphrase ledger with
  evidence-linked rendering and review findings, employer/project sub-heading
  hierarchy in resume groups, artifact manifests with verify-export tamper
  proofs, and the F18 research-record template in interview prep.
- Previous batches this day: wrapped requirements (N04), document-specific coverage
  (N05), canonical requirement dedupe (N08), weights validation (N21), quoted
  MIME charsets (N22), seniority preference labeling (G06), the saved digest-bound
  assessment contract, DOCX source order and hyperlink targets, indented heading
  guard, original-coordinate evidence spans with joined-span references, typed
  `EmploymentRecord`s with chronology validation, `SourceDocument` hashes,
  `Job.content_sha256`, fused-word rejection, right-edge glyph-run checks, malformed
  font/annotation hardening, NFC normalization, and typed review findings.
- Two frozen benchmark reruns (with distinct fresh output directories) reproduce the
  corpus end-to-end with zero failures; the second includes the paraphrase/mapping/
  hierarchy batch and renders 47 employer groups.
- New receipt tests cover canonicalization, private-host/credential rejection, screenshot
  hashing and symlink rejection, duplicate evidence, pre-application transition,
  later-stage preservation, report labels, CLI round trips, evidence filters, v1-v4
  restore migration and forged job/package references.
- New consent/recovery tests cover interleaved approval, cascading revocation, orphan
  approvals and interview-note preservation. New matching tests cover denied alias
  tags, `machine learning`/`without downtime` positive context, learning/aspiration
  rejection and `York` vs `New York` location identity.
- New posting-guard tests cover hidden, aria-hidden, inline-style and visually-hidden
  text, plus fail-closed handling of a posting containing only hidden instructions.
- Restore rejects declared v3 backups missing `job_revisions`, publishes nothing on
  failure and leaves no staging files behind.
- Ruff lint and format pass.

Limits of the evidence: tests use fictional receipts. A recorded receipt means the
candidate supplied evidence of the required shape; CareerKit did not contact the
employer, so it cannot call the application independently verified.

## 7. Phased roadmap

Effort ranges assume one experienced implementer plus independent review; they are not
delivery promises.

| Phase | Effort | Scope | Exit gate |
| --- | ---: | --- | --- |
| A: consent and recovery | 3–5 days | N01 exact-version/digest approval (shipped); N06 effective-approval predicate (shipped); N17 non-destructive interview prep (shipped). | Interleaving, revoked-ancestor and note-preservation tests pass; export cannot approve unseen content. |
| B: eligibility and matching truth | shipped | N02/N03/N05/N07/N04/N08 shipped; G04 mapping library shipped (full/partial, credit-conservative); G05 completeness + evidence/preference separation shipped; G06 labeled. Assessment contract digest-bound. | Adversarial resolve verified in-suite; report coverage equals rendered-document claims; held-out labels still required for 9.5. |
| C: source and document truth | shipped-scoped | N09–N12 (shipped); G01/G02 conservative typed records + source hashes (shipped); hidden gate (shipped); N13/N14/N16/N18 (shipped); G08 typed findings (shipped); F07 hierarchy groups (shipped); G07 paraphrase ledger (shipped, guard-checked). Remaining: F07 multipage templates review, stored editorial resolutions UX, visual raster + ATS extraction release checks, and the reviewed mapping restore/merge UX. | Every accepted claim resolves to a source span in imports and postings; representative PDFs still need today's visual raster pass. |
| D: workflow breadth | 5–8 days | Batch rank; second ATS; outcome/follow-up loop; F16 artifact manifest; F17 board limits; F18 sourced interview records. | Multi-role run is repeatable; recovery preserves state; no duplicate external send can be inferred from a receipt. |
| E: evidence and release | 3–5 days | F19 host matrix; F20 blind comparison; docs reconciliation; release gate report. | Blind preference ≥65% or an honest inconclusive result; every claim mapped to evidence; docs agree. |

Sequence matters: A before richer generation, B before document scoring claims, C before
visual/ATS release claims, E only after the product stops changing.

## 8. Release gate checklist for 9.5

| Gate | Evidence required |
| --- | --- |
| Consent | Approval binds displayed version + dependency revisions; unseen/interleaved content rejected; no effective-approval leak. |
| Recovery | v1-v4 restore, forged references, triggers, partial files, kill/restart between stages; no duplicate external send. |
| Meaning | Every accepted requirement/claim resolves to source span/context; hidden-content and empty-input cases fail closed. |
| Matching | Zero false-eligible decisions on explicit hard-constraint cases; polarity and duplicate-requirement tests pass. |
| Ranking | Precision@5 ≥0.8 and nDCG@10 ≥0.8 on held-out labeled sets; report per-profile results. |
| Tailoring | Human relevance/clarity ≥4/5; document coverage matches actual selected claims; no concealed mandatory omission. |
| Grounding | Zero observed unsupported employers/dates/degrees/metrics/technologies across ≥500 reviewed/adversarial documents. |
| Documents | Complete extractable text, word boundaries, glyph bounds, reading order, visual review and ATS extraction check. |
| Tracking | Receipt-backed vs self-reported is unambiguous; duplicate evidence rejected; outcomes preserve evidence. |
| Comparative | Blind pairwise preference ≥65% versus agreed baselines, with uncertainty; otherwise do not claim superiority. |
| Docs/ops | Host matrix executed, packaged install works, failure rates disclosed, docs and commands agree. |

## 9. Risks and explicit non-goals

- **No automatic submission.** The receipt ledger records evidence after the fact; it
  never sends an application, logs into an employer account or bypasses a human challenge.
- **No independent verification claim.** Receipts are candidate-supplied. Employer
  confirmation remains the authority.
- **No OCR or semantic guarantee.** Scanned resumes, complex scripts and RTL layout
  remain limited until separately validated.
- **No legal eligibility inference.** Unknown location/authorization stays unresolved.
- **No ATS score or interview probability.** Document parseability and job fit stay
  separate.
- **No score inflation through more templates, more applications or more tests.**
  Qualification mismatches remain mismatches even when conversion drops.
- **9.5 is scoped.** It means the documented Codex/local-first workflow passes the gates
  above; it is not a universal “best product” claim.

## 10. Immediate next actions

1. Through the campaign (2026-11-09): consent/recovery, matching truth, assessment
   contract, provenance, document validation, mapping library and paraphrase ledger
   are shipped with regressions (328 tests).
2. Next fixes (priority order): G11/G12 second lawful provider + rate scheduling;
   F16 full artifact archive in backups/restores; G03/G10 reimport merge and
   freshness UX; G09 attestation boundary; G20 parser isolation; shaped-script
   coverage (G24/N15 follow-up); G17 report views for follow-ups.
3. Then the 9.5 evidence gates that code cannot supply: held-out labeled ranking,
   human tailoring review, ≥500-doc grounding run, blind comparative preference
   (F20), host matrix (F19), plus a fresh visual raster pass of regenerated PDFs.
