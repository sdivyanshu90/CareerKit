# CareerKit: comprehensive audit, market research and repair plan

**Date:** 2026-11-09. **Audited source:** `5da7667dbaf14a266894d8e9e5fdb80a9853759f`.
**Deliverable:** research and implementation plan; the repairs below are not implemented by this document.

## 1. Executive decision

CareerKit is a credible local persistence/validation foundation, but it is **not yet a
competitive application-writing product**. Keep the approximate **5/10 product assessment**;
do not increase it because files exist, tests pass, or an agent successfully sends an
original resume through a browser or Gmail. Those external operations do not demonstrate
that CareerKit's matching, tailored writing or native workflows produce good results.

The central problem is architectural: prose requirements are compared with prose facts
using exact phrases and broad negation heuristics; every approved fact is retained;
and review proves that generated text equals the deterministic draft, not that the
right evidence was selected or that the application is good. More aliases, larger
prompts and more provider integrations cannot repair this reliably.

**Immediate order:** prevent approval/data-loss errors → preserve source meaning →
introduce typed requirements and reviewed evidence mappings → calculate useful fit
and uncertainty → select and write truthful application content → verify documents →
prove usability and competitive quality. Discovery expansion follows the dependable slice.

“Best in the market” cannot be established by this audit. A defensible initial target
is **the most trustworthy and useful local-first application assistant for existing
Codex users**, measured against named alternatives on the same tasks. Market leadership
requires independent comparisons and user evidence, not a self-assigned score.

## 2. Scope, methods and evidence quality

This audit covers the original requested journey: Onboard → Discover → Evaluate →
Select → Tailor → Review → Export → Track → Prepare, plus privacy, security, packaging,
Codex behavior, extensibility and release governance.

Executed now:

- Full suite: **192 passed, 4 expected failures**, in 1.90 seconds on this Linux environment.
- Ruff lint and format: passed. Expected failures remain F01/F02/F08/F09; they are not passes.
- Four independent read-only code reviews and fictional probes. Production code was not changed.
- Additional network/provider suite: 53 passing tests; document/profile/skill subset: 22 passing.
  These overlap the full suite and must not be added to 192 as extra independent coverage.
- Current primary-source research on the reference, commercial products and open-source alternatives.

Historical evidence, not repeated in this audit:

- [25 live-posting benchmark](live-job-benchmark.md) and [fresh recheck](live-refresh-benchmark.md).
- [24-posting saved-corpus rerun](remaining-applications-benchmark.md): all scores zero;
  one resume body; one letter evidence body; all selected all 27 benchmark facts;
  48 PDFs passed existing validation despite usefulness failures.
- The benchmark profile intentionally lacked preferences. Some zero dimensions therefore
  reflect unknown preferences; the full-sentence matching defect is independently reproduced.
- Real application sends used the original resume and external agent workflows. They
  validate neither tailored writing nor an application-submission feature in the CLI.

Evidence labels used in [the machine-readable register](audit-gap-register.csv):
**P** = reproduced behavior; **B** = saved benchmark result; **I** = source inspection;
**U** = unexecuted coverage; **M** = market/documented capability gap. One behavior can
have several consequences; repeated reports are not counted as independent discoveries.

The audit cannot find every possible defect. This is the known-gap inventory plus an
explicit verification backlog, not a claim of exhaustive security or market coverage.
All new probes use fictional data. No resume/contact/salary information or private
application receipts are included in these public research artifacts.

### Supporting reports and reproducibility

- [Matching, requirements and approvals](audit-evidence/matching-audit.md)
- [State, profile, tracking and CLI](audit-evidence/state-audit.md)
- [Security, fetch boundaries and backups](audit-evidence/security-audit.md)
- [Documents, onboarding, localization and experience](audit-evidence/experience-audit.md)
- [Probe instructions](audit-evidence/README.md)

Reports retain their original temporary-path references for provenance. Archived
scripts in the same directory provide durable reproductions. Some additional cases
were run inline by reviewers; the report gives their input and result even where no
standalone script was captured. Do not imply every prose observation is automated.

## 3. What market research changes

These are **documented capabilities**, not hands-on comparative performance results.
No competitor was given candidate data, subscribed to, or measured for hiring outcomes.
Prices, market share, security superiority and ROI were not established. An undocumented
feature is unknown, not necessarily absent. Do not reuse competitor code/assets without
checking the exact applicable license and notices.

| Alternative | Verified capability relevant to CareerKit | Implication |
| --- | --- | --- |
| [Reference ai-job-search](https://github.com/ai-job-search-dev/ai-job-search) | Drafter/reviewer application methodology, broader portal workflows, interview/outcome workflows; actual Codex portal skills and a thin-pointer AGENTS design | Preserve its substantive review and requirement coverage; improve native orchestration and state rather than renaming Claude files. [AGENTS](https://github.com/ai-job-search-dev/ai-job-search/blob/master/AGENTS.md), [apply pipeline](https://github.com/ai-job-search-dev/ai-job-search/blob/master/.claude/commands/apply.md) |
| [Resume Matcher 1.4](https://github.com/srbhr/Resume-Matcher/releases/tag/v1.4.0) | Documents agent mode including Codex, no-key agent workflow, writing critique/rewrite, fact checks, evidence-based letters and code-selected bullets | Codex support, local use and grounded writing are already competitive territory; inspect and benchmark these capabilities rather than claiming uniqueness. |
| [Huntr](https://help.huntr.co/en/articles/12241684-job-match-score) | LLM-weighted qualifications, responsibilities, keywords and title alignment; [base versus tailored resumes](https://help.huntr.co/en/articles/12824077-understanding-huntr-s-resume-builder) | Whole-sentence exact matching is below user expectations. Show requirement coverage and useful evidence selection, while preserving reproducible arithmetic. |
| [Teal](https://www.tealhq.com/tools/resume-builder) | Resume editing, job comparison, keyword feedback and connected tracking workflows | A complete correction/review journey matters as much as a schema and CLI. Avoid copying a broad hosted product's entire surface. |
| [Jobscan](https://www.jobscan.co/) | Documents matching based on skills/education/title/keywords and formatting feedback | Keep document parseability separate from job suitability. Do not claim an ATS or hiring probability from an internally generated score. |
| [Simplify Copilot](https://help.simplify.jobs/help/articles/2415391-use-copilot-to-autofill-applications) | Profile/document-assisted form filling, required-field review and user final submission in this documented workflow | Clear human handoff and actual confirmation are important. Do not treat a button click as an application receipt. This page does not establish the behavior of every Simplify product/tier. |
| [Reactive Resume](https://docs.rxresu.me/self-hosting/docker) | Self-hosting with Docker and a broad documented resume/editor/workspace surface | Privacy/ownership are not unique either. CareerKit should differentiate through low setup burden and verifiable provenance, not merely self-hosting. |
| [OpenResume](https://github.com/xitanggg/open-resume) | Open-source resume builder/parser; documented browser-local operation | Private document editing has lighter alternatives. Keep CareerKit's default CLI/skills installation simple and make any future editor optional. |

### Proposed competitive position

1. Every substantive rendered claim has an inspectable lineage to candidate-approved
   evidence, including employer/context, qualifiers and original source spans.
2. Fit recommendations expose which constraints are met, unmet or unknown and why;
   changing a mapping visibly changes reproducible arithmetic.
3. The existing Codex session supplies semantic reasoning and writing. No separate API
   key, hidden model request, orchestration server or forced provider account is required.
4. Data, drafts, reviews, approvals and recovery artifacts remain user-owned and local;
   outgoing operations are explicit and separately recorded.
5. A user reaches a useful first evaluation quickly and can inspect/correct every stage.

These are target advantages. The current code does not satisfy all five. Do not market
“only”, “most accurate”, “fabrication-proof”, “ATS guaranteed” or “best” without evidence.

## 4. New reproduced failures: highest-priority findings

**P1** means blocks trustworthy recommendation, factual meaning, consent or data retention.
**P2** means substantial reliability/quality repair. These priorities are not CVSS ratings.
The detailed reports include functions, inputs, repairs and acceptance checks.

| ID | Priority | Reproduced failure | Required repair and acceptance |
| --- | --- | --- | --- |
| N01 | P1 | Interactive approval displays package A but can approve newer B created during confirmation | Bind displayed version/digest and dependency revisions; compare and insert approval transactionally. Interleaving must reject B without approval. |
| N02 | P1 | A negative JS fact with JavaScript alias earns a positive match | Aliases must map to original spans/polarity, never synthetic appended positive text. Denial remains denial under aliases. |
| N03 | P1 | “machine learning” / “without downtime” suppress valid Python evidence | Scope polarity to the asserted qualification; positive technical achievements survive, aspirational skill text does not prove experience. |
| N04 | P1 | Wrapped SQL requirement and following Linux bullet disappear silently | Preserve list blocks and continuations; retain unresolved spans. Complete requirement plus following bullet must survive. |
| N05 | P1 | Application report marks a requirement covered by facts excluded from its resume | Separate profile fit from document coverage and evaluate each rendered document against its own claim IDs. |
| N06 | P1 | Approved child remains usable after parent approval is revoked | Shared effective-approval predicate across ranking, drafting and interview; revoke descendant validity consistently. |
| N07 | P1 | Hard location “York” accepts “New York” | Structured city/region/country identities and explicit ambiguity; no substring-based eligibility. |
| N08 | P2 | Repeated Python requirements inflate score from 17.5 to 31.5 | Canonicalize equivalent requirements and preserve grouping; repeated clauses must not increase fit. |
| N09 | P1 | DOCX tables moved after all paragraphs, changing experience into education | Traverse body blocks in source order and preserve entry context; interleaved tables retain correct attribution. |
| N10 | P1 | Indented employer heading merges into prior achievement and changes its parent | Source-aware block segmentation; ambiguity must be reviewed, not silently attributed. |
| N11 | P2 | DOCX hyperlink labels survive but destination URLs disappear | Extract safe relationship targets without fetching; retain label and source location. |
| N12 | P2 | Evidence line references are wrong after blank-line filtering; joins lack spans | Preserve original coordinates and joined spans against an archived source revision. |
| N13 | P2 | PDF “DataScience” passes expected “Data Science” validation | Preserve token/word boundaries while allowing justified wrapping; reject changed words. |
| N14 | P2 | Right-edge glyph clipping passes anchor-only PDF validation | Check span/glyph bounds and margins, not just starting baselines; add raster review. |
| N15 | P2 | Malformed custom TTF raises uncaught font exception | Normalize known font errors, preserve atomic output cleanup and actionable CLI errors. |
| N16 | P2 | Decomposed Latin name fails despite supported composed equivalent | Consistent NFC presentation normalization before glyph checks; preserve original evidence. |
| N17 | P1 | Regenerating interview prep silently overwrites saved coaching notes | Version generated prep and preserve user/research notes; no implicit replacement. |
| N18 | P2 | Malformed PDF annotation raises uncaught AttributeError | Validate annotation/action types; retain valid text or provide controlled fallback. No code execution was demonstrated. |
| N19 | P2 | Valid schema-v2 backup rejected despite supported Store migration | Accept validated supported migration sources; migrate staging copy before publication. |
| N20 | P2 | Declared schema-v3 backup missing job_revisions is accepted then crashes | Validate complete version-specific schemas and staged migrated data before atomic publish. |
| N21 | P2 | Scalar weights JSON triggers unhandled TypeError | Validate object shape before conversion; malformed weights fail cleanly without source data dumps. |
| N22 | P2 | Quoted Latin-1 charset is missed and valid posting decoding fails | Standard MIME parameter parsing with explicit codec policy and safe decode errors. |

These **22 cases are deduplicated across the four review reports**; several overlap
broader historical failure families. They are not 22 remote security vulnerabilities.
Some renderer/CLI consequences are source-inferred after a reproduced library failure;
the supporting reports state that narrower evidence. Existing F01–F09, generic letter
repetition and seniority-as-preference scoring remain in the register separately.

### Previously repaired behavior must stay repaired

F10's profile dependency check, F11's changed-posting revisions and targeted F12/F13
modality/policy cases have regressions. Keep them. The approval race is a different
version-binding defect; stale unchanged retrieval timestamps are a separate freshness
problem. Fixing one branch is not proof that the whole family is closed.

## 5. Complete known-gap inventory and original requirements

[audit-gap-register.csv](audit-gap-register.csv) is the actionable inventory: every row
has evidence class, affected area, fix, acceptance check, dependency and release gate.
It includes the new cases above, existing open failures and the following missing or
insufficient capabilities. Supporting sources are linked in the four domain reports.

| Original area | Current useful capability | Main remaining gap |
| --- | --- | --- |
| Onboarding | PDF/DOCX/Markdown/paste imports, corrections and explicit fact approval | No robust structured employment/education extraction, immutable source objects/spans, merge preview, source-preserving revision recovery; DOCX/context failures. |
| Discovery | Safe public Greenhouse and URL/manual import, dedup/filter interfaces | One provider; sparse salary/seniority extraction; no source registry/cache/rate coordination; freshness lacks separate retrieval events. |
| Evaluation | Saved inputs, weights, arithmetic and evidence IDs | Natural-language scoring collapses; aliases/negation, repeated clauses, geographies and tenure are unreliable; preferences confused with qualifications. |
| Selection | Explicit fact IDs and automatic parent context | Default retains all facts; no relevance/coverage/length budget with exclusion reasons. |
| Tailoring | Extractive MD/letter, immutable drafts | No safe semantic writing contract; identical generic letters; good paraphrase requires unnecessarily changing source facts. |
| Review/approval | Deterministic checks and skill reviewer step | Exact version race; text identity is not semantic grounding; editorial review findings lack a first-class artifact/issue resolution flow. |
| Export | Portable ReportLab, extractable PDFs, page/font options | Word boundaries/glyph bounds, employer hierarchy, locale/shaping, distinct document length policies and broader visual/ATS compatibility. |
| Tracking | SQLite statuses/history, job revisions, report | No typed submission evidence/channel/attempt state; historical applied dates, source-to-artifact links, overdue tasks and artifact-complete recovery need work. |
| Interview | Grounded scaffold and Codex conversational skill | Destructive regeneration, unsourced company research, no structured mock sessions/feedback/STAR completeness or progress. |
| Privacy/security | Private local state, URL pinning, bounded fetch, explicit approvals | Backup validation, document resource isolation, file-retention policy and host approval semantics need stronger evidence; not encrypted by default. |
| Codex/DX | Six native skills, deterministic CLI, lockfile and CI matrix | Behavioral host evals, source-independent installed workflow, packaged-wheel CI, diagnostics/configuration, migration/backward compatibility and documentation drift. |

Phase-3 items such as Gmail/calendar integration, browser filling, local semantic
search and a marketplace remain **deferred**, not failures of the original v1 scope.
External manual operations during this session do not make those product features shipped.

## 6. Architecture changes that repair the causes

Retain Python, Pydantic, SQLite, Typer, ReportLab and native skills. Do not introduce a
cloud backend, heavy frontend or separate agent orchestration framework to fix quality.

### 6.1 Typed facts with immutable source objects

Add versioned SourceDocument, SourceSpan, Employment, Education, Project, Achievement
and Evidence records. Keep raw source hash, private extraction text, parser version,
page/block/line coordinates, and candidate attestation separately. Facts reference
stable record IDs; imported source claims are not automatically approved.

Represent organization, title, dates, employment type, scope, tools, metrics, qualifiers
and links independently. Preserve overlap and unknown dates. Do not infer full-time,
paid tenure or expert proficiency from dates, tags or project headings. Candidate
corrections create revisions; meaning changes invalidate affected approvals and drafts.

Migrate additively from schema v1 facts/current SQLite v3. Retain a lossless legacy fact
view and old package snapshots. Validate backup restore before changing schemas again.

### 6.2 Requirement expressions instead of strings

Each requirement needs original text/span, modality, category, qualifiers, alternatives,
logical group and extraction status. Categories include skill, responsibility, tenure,
education/certification, location/arrangement, authorization, language and compensation.

Preserve AND/OR: “Python or Go” is one alternative group, not two missing skills.
“Three years in Python” has language and duration facets; language evidence alone
cannot establish the duration. Unknown and unclassified source blocks remain visible.
Separate policies/benefits from qualifications and preserve contradictions as evidence.

Use deterministic structural parsing first. Codex may propose schema-validated semantic
extraction for ambiguous content. Retain source spans and compare against the actual
posting; schema validation alone does not prove interpretation. No invented facts or
silent requirement removal to improve scores. Store provider ID, content revision,
retrieved_at, last_checked and availability status independently.

### 6.3 Reviewed semantic mappings, deterministic final scores

Introduce Assessment artifacts with requirement IDs, approved fact/source IDs, supporting
quotes, facet coverage, polarity, full/partial/unknown/contradicted status, rationale,
confidence/provenance, and reviewer outcomes. Semantic explanations come from the current
Codex session; Python validates references, dependencies, allowed values and arithmetic.
No separate model API or invented subagent API is required.

Do not let an unconstrained model provide arbitrary 0–100 dimension values. Persist a
versioned rubric and mappings. Approved aliases do not override denials, create new
skills or turn learning into professional experience. Use a shared effective-evidence
approval function, including ancestor context, in every consumer.

Proposed scoring contract, to calibrate in evaluation:

- **Eligibility:** eligible / ineligible / unresolved, with explicit evidence; never
  inferred from absence of a dealbreaker. Work authorization and location are separate.
- **Demonstrated fit:** weighted supported facets / all applicable facets; unknown
  contributes no demonstrated credit. OR groups score by best supported alternative.
- **Assessment completeness:** weighted assessed facets / all applicable facets.
- **Partial support:** fixed rubric credit only for the facets actually established;
  critical tenure/license/authorization gaps stay visible and can veto recommendations.
- **Preferences:** separate utility indicator for desired direction, salary and work mode;
  a desire to be senior is not evidence of senior-level experience.
- Display any compatibility 0–100 number with completeness, uncertainty and gate outcomes.
  It is not a calibrated interview probability, ATS result or labor-market percentile.

Keep a legacy-score identifier for old evaluations. Changing a mapping, rubric or source
creates a new assessment; identical frozen inputs reproduce the same result. De-duplicate
semantically equivalent requirements before weighting and retain their source mentions.

### 6.4 Tailoring as constrained evidence selection and writing

Create a SelectionPlan: target requirements, chosen fact IDs, approved parent context,
ordering, document length budget and reasons for inclusion/exclusion. Optimize relevant
coverage under truthful chronology and page/word limits. Do not force different text
for near-identical roles merely to pass a diversity test.

Create DraftDocument and Claim records: rendered span → source fact IDs → approved
source facets. Allow reordered/extractive wording first, then reviewed paraphrases.
A paraphrase is a representation of evidence, not a new historical fact to add to the
master profile. Dates, employers, degree names, technologies, numbers, tense and scope
must remain constrained; “simulated”, “local mock”, and pending-review qualifiers survive.

The cover letter should select two or three relevant examples, explain contribution
and acknowledge material gaps without generic filler. Company statements must link to
sources or be labeled as hypotheses. Do not fabricate enthusiasm, customer ownership,
metrics or reasons for leaving. Required personal motivations/questions go to the user.

Generate two distinct reports: **profile-to-job fit** and **document-to-job coverage**.
A Rust fact omitted from the submitted resume cannot be reported as covered in that
resume just because it exists elsewhere in the profile.

### 6.5 Review and approval as explicit state

Store typed factual/editorial/layout findings, severity, evidence and resolutions.
Use a separate native reviewer context when available; otherwise disclose a separated
review pass. An independent model review still does not prove truth.

Approval binds immutable package version/digest, selected evidence/context revisions,
posting revision, assessment/rubric, rendered document hashes and export configuration.
Capture that tuple before presentation and compare-and-insert transactionally. If it
changes during confirmation, fail and redisplay; never approve the latest unseen draft.

Call CLI `--yes` an operator attestation, not cryptographic proof of human consent.
A local process running as the owner remains trusted; stronger host-provided approval
receipts can be supported when documented and available. Do not invent a secure UI/API.

### 6.6 Documents, interviews, recovery and optional future submissions

Render typed employment/project groups with dates and keep-with-next rules; validate
word boundaries, text completeness, glyph bounds and supported-script reading order.
Normalize Unicode presentation consistently. Fonts need verified licenses and explicit
coverage; custom TTF alone does not solve Arabic/Indic shaping. Keep a simple ATS-first
single-column default; do not claim universal ATS compatibility.

Version generated interview prep separately from user notes and sourced research.
Store company facts with URL/date, likely topics as hypotheses, and STAR story evidence
with missing situation/action/result prompts. Mock interviews need answer/feedback
records, never invented accomplishments or interview outcomes.

Backup/restore must include validated database history and an optional manifest of
original sources, immutable exports, template/font versions and hashes. Stage, migrate,
validate and publish atomically. Provide dry-run restore, inspectable retention/deletion
scope, and safe recovery from supported older schemas.

In the existing tracking product, a manual Applied status should remain supported as
user testimony. Add optional channel/evidence metadata; never mislabel manual testimony
as independently verified. If future authorized form assistance is implemented, keep
attempt state separate: prepared → approved → filling → user challenge → submitted
unconfirmed → employer confirmed / rejected / failed. Email SENT is a distinct channel
result, not proof that an employer has acknowledged receipt. CAPTCHA/login must hand
off to the user. Do not add automatic submissions to v1 as a shortcut to improve a score.

## 7. Measurable evaluation and release gates

All thresholds below are **proposed targets**, not achieved results. Pre-register the
rubric before tuning. Raise the product rating only when the relevant gates pass.

### Benchmark design

1. Preserve the frozen 25/24 source snapshots privately as regressions; do not replace
   them with easier jobs or silently corrected requirements.
2. Build at least 100 permission-compatible postings across backend, AI, FDE, senior
   contrasts and deliberately ineligible roles, with diverse employers, regions and
   formats. Add at least 10 varied fictional candidate profiles; real profiles require
   separate consent and must stay outside Git.
3. Have two independent qualified human reviewers label requirements, evidence support,
   eligibility and recommendation; adjudicate disagreements. LLM reviews can assist,
   not substitute for an independently labeled gold set.
4. Split by employer/profile family to reduce leakage. Reserve a held-out test set and
   adversarial suite; retain insufficient-positive cases rather than deleting failures.
5. Compare against full-resume/no-tailoring, current lexical baseline, an independent
   Codex-only workflow, the reference, and accessible competitors using identical facts
   and postings. Obtain any needed accounts separately; no unauthorized scraping or uploads.
6. Report sample sizes, failures, missing labels, reviewer agreement and uncertainty.
   Use paired/profile-clustered confidence intervals; do not infer a hiring uplift from
   a small nonrandom application sample or count SENT mail as a successful career outcome.

| Gate | Proposed acceptance |
| --- | --- |
| Consent and retention | No unseen-version approvals; no lost notes; all supported backup migrations/invalid-backup rejection tests pass |
| Source meaning | Every accepted claim resolves to its source span/context; no silent unclassified must-have drops in adversarial corpus |
| Extraction | ≥95% must-have recall and ≥97% classification precision on adjudicated held-out clauses; all critical negation/alternative/tenure cases explicitly accounted for |
| Eligibility | Zero observed false-eligible decisions on explicit hard-constraint cases; unknown stays unresolved; report denominator and confidence limits |
| Ranking | Precision@5 ≥0.8 and nDCG@10 ≥0.8 on suitable labeled sets; exceed lexical baseline and report per-profile results, not just averages |
| Grounding | Zero observed unsupported employers/dates/degrees/metrics/technologies across ≥500 reviewed/adversarial documents; not a guarantee of zero production error |
| Tailoring | Human relevance/clarity ≥4/5; relevant evidence precision/coverage improve over full-resume baseline; no mandatory fact omission concealed by score |
| Comparative quality | Blind pairwise preference ≥65% versus agreed baselines, with uncertainty reported; if inconclusive do not claim superiority |
| Documents | Complete extractable text, preserved word boundaries, glyph bounds and reading order; representative multipage layouts/scripts visually reviewed |
| Recovery | Kill/restart/restore between stages preserves state and cannot duplicate external sends; no published partial export or invalid restore |
| Codex journey | New user completes onboarding→correct→evaluate→review→export→track in CLI and IDE on supported OSes; actual host/version recorded |
| Setup/performance | First useful evaluation within 10 minutes after prerequisites/input availability for ≥90% of pilot users; measure active time, interaction count and model latency separately |
| Operations | Report real failure rate, time per reviewed application, intervention rate, source coverage/freshness and optional model/token cost when observable |

Do not optimize for a specific nonzero score, more templates, more applications sent,
100% command exits, or more tests. Those are insufficient product outcomes. Required
qualification mismatches should remain mismatches even when that reduces conversion.

### Score improvement contract

The prior 5/10 was a qualitative judgment, not an audited industry ranking. Use this
internal rubric going forward: application truth/relevance 25%, matching/eligibility 20%,
onboarding/source quality 15%, privacy/consent/recovery 15%, usability/Codex/DX 15%,
documents/locale 10%. Publish evidence per area; avoid false decimal precision.

- **Approximately 7/10:** safety/data gates closed and genuinely useful, reviewed
  single-role vertical slice works across representative profiles; no automatic claims
  of maturity merely because known xfails were removed.
- **Approximately 8–9/10:** repeatable multi-role quality, held-out ranking/document gates,
  clean platform onboarding, competitive blind review and reliable recovery.
- **Market-leading claim:** sustained independent comparisons and successful user task
  evidence in the defined Codex/local-first segment. Cannot promise 10/10 or “best overall”.

## 8. Implementation sequence, dependencies and reviewable PRs

Estimates are planning ranges for one experienced implementer plus independent review,
not delivery promises. Complexity, annotation access and cross-platform results can
change them. A working vertical slice should emerge before all phases finish.

| Phase | Approximate effort | Deliverables / exit condition |
| --- | --- | --- |
| 0: freeze evidence | 1–2 engineering days | Corpus manifest, issue/register IDs, reproducible probes promoted to real tests, current acceptance summary; no claims of fixed behavior |
| 1: protect meaning/consent | 4–7 days | N01/N06/N09/N10/N12/N17/N19/N20 fixed; other parser/font/CLI boundary errors covered; backup/approval/notes gates pass |
| 2: useful single-role slice | 8–12 days | Typed requirement groups/source spans, saved assessment mappings, deterministic score/uncertainty, meaningful evidence selection and document-specific coverage; frozen benchmark reviewed |
| 3: writing/documents/UX | 7–12 days | Reviewed paraphrases and letters, claim ledger, preview/diff, structured resume rendering, Unicode/document validation, guided profile correction and skill behavior evals |
| 4: broaden and harden | 5–10 days | Source registry, lawful second ATS provider, freshness/cache/backoff, complete artifacts backup, profile recovery, packaged install and platform matrix |
| 5: competitive pilot | 2–4 calendar weeks, partly parallel | Held-out annotation, blind comparisons, 5–10 initial consenting users then larger validation; publish limits/results and address failures before v1 claims |

Suggested PR order (each independently reviewable):

1. Approval expected-version/digest compare-and-insert; parent-effective approval and revocation.
2. Version-specific restore validation/migration; non-destructive interview generation.
3. Ordered document blocks, safe links, source span/hash objects and import error taxonomy.
4. Typed candidate employment/education/context records with compatible legacy migration.
5. Requirement expression AST, unresolved-span reporting and typed eligibility fields.
6. Assessment/mapping contract and deterministic facet score/completeness; dedup/polarity tests.
7. SelectionPlan, role-specific content and separate profile/document coverage reports.
8. Claim-linked paraphrase/review artifacts and grounded letter generation through Codex.
9. Typed document templates, Unicode, glyph/word-boundary checks and visual regressions.
10. Guided inspect/correct/diff CLI, profile history, reports and source diagnostics.
11. Provider registry, one additional documented ATS connector, safe caching/rate/freshness.
12. Packaged-wheel/host/platform acceptance, benchmark reproducibility and comparative pilot.

```mermaid
flowchart LR
    A[Consent and recovery] --> B[Source meaning and typed records]
    B --> C[Requirements and eligibility]
    C --> D[Reviewed evidence mappings]
    D --> E[Reproducible fit and uncertainty]
    D --> F[Selection and grounded writing]
    F --> G[Review and exact-version approval]
    G --> H[PDF and artifact validation]
    E --> I[Blind user evaluation]
    H --> I
    B --> J[Provider freshness and expansion]
    J --> I
```

### First sprint: exact next actions

Start with N01. The known approval race can approve unseen content and must be addressed
before richer drafting increases the amount that can change. Then N06 and N17 prevent
inconsistent approval and lost interview notes. Repair N19/N20 before any new schema.
Promote the corresponding probes into meaningful regression tests, implement one fix
at a time, remove the related expected-failure marker only when justified, run affected
and full checks, and commit. Follow with DOCX/context/source-span work before scoring.

The next implementation task should be **PR1**, not more provider hunting or a new UI.
No rewrite of the entire project is required. Preserve safe fetches, SQLite history,
private storage, original-source truth and the working MD/PDF interfaces while replacing
the quality bottlenecks behind stable contracts.

## 9. Explicit non-goals and verification debt

- No automatic LinkedIn scraping, CAPTCHA bypass, credentials access or silent profile upload.
- No separate paid AI API required for the core; optional future integrations require explicit setup.
- No mass-auto-apply target as a quality benchmark. User-authorized sends remain separately logged.
- No ATS-ranking guarantee, score-to-interview probability, or inferred legal eligibility.
- No speculative runtime adapters, hosted service, large frontend, marketplace or Gmail/calendar
  feature before the core gates pass. Optional local preview can be a static HTML artifact first.
- No claim of Windows/macOS/IDE correctness from Linux-only observations. CI configuration is
  not an executed result. Live competitor workflows, recruiter outcomes and broad accessibility
  remain unmeasured until the proposed evaluation runs.
- Local storage is not local model inference or encryption. Explicitly describe Codex processing,
  consent, retained backups, cloud-synced paths and source-query disclosure.

## 10. Sources and continuation

Sources accessed during this audit, 2026-11-09; mutable pages may change. Capabilities
are vendor/maintainer documentation unless explicitly measured above.

1. [Reference repository](https://github.com/ai-job-search-dev/ai-job-search), [AGENTS](https://github.com/ai-job-search-dev/ai-job-search/blob/master/AGENTS.md), [apply specification](https://github.com/ai-job-search-dev/ai-job-search/blob/master/.claude/commands/apply.md). Earlier pinned implementation analysis: [reference-analysis.md](reference-analysis.md).
2. [Resume Matcher README](https://github.com/srbhr/Resume-Matcher), [1.4 release](https://github.com/srbhr/Resume-Matcher/releases/tag/v1.4.0).
3. [Huntr score](https://help.huntr.co/en/articles/12241684-job-match-score), [resume workflow](https://help.huntr.co/en/articles/12824077-understanding-huntr-s-resume-builder).
4. [Teal resume builder](https://www.tealhq.com/tools/resume-builder).
5. [Jobscan scanner documentation](https://www.jobscan.co/).
6. [Simplify supported autofill/review workflow](https://help.simplify.jobs/help/articles/2415391-use-copilot-to-autofill-applications).
7. [Reactive Resume self-hosting](https://docs.rxresu.me/self-hosting/docker).
8. [OpenResume source and README](https://github.com/xitanggg/open-resume).
9. [Official Codex skills documentation](https://learn.chatgpt.com/docs/build-skills), [official skills eval guidance](https://developers.openai.com/blog/eval-skills). Preserve concise native metadata/progressive disclosure and evaluate actual behavior; do not invent slash commands, model-provider auth or delegation APIs.
10. Internal evidence: [failure register](failure-register.md), [parser repairs](parser-repair-checkpoint.md), [acceptance record](validation.md), [remaining-posting benchmark](remaining-applications-benchmark.md), and the four archived domain reports.

To resume: inspect current Git status and this audited baseline, read the gap CSV and
PR1 acceptance checks, then create a small implementation branch/checkpoint. Real data
and external application journals remain private and are not prerequisites for the
fictional defect reproductions. This document does not mark the separate application
submission target complete and introduces no new external submissions.
