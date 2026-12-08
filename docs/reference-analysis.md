# Reference analysis

Inspected on 2026-11-01: [ai-job-search-dev/ai-job-search](https://github.com/ai-job-search-dev/ai-job-search), commit [`7f01d752516d955a694271f75ee5534bc344873a`](https://github.com/ai-job-search-dev/ai-job-search/tree/7f01d752516d955a694271f75ee5534bc344873a). This is a source inspection, not a claim that its live providers or complete agent workflows were executed. Paths below refer to this pinned snapshot. CareerKit is a distinct implementation; no reference source code, templates, fonts, or prompt passages were copied.

## Current upstream comparison, November 28, 2026

The current inspection covers upstream commit [9078cad](https://github.com/ai-job-search-dev/ai-job-search/tree/9078cad68fb3847f41b9ee3657998a1ab555c1d1). The six bundled portal skills described in the November 1 snapshot have moved out of the main repository. The current AGENTS.md still supports Codex. It directs agents to shared Claude specifications and explains how to install portable search skills separately. The checkout has three Claude skills, twelve command files and three named reviewer/fetcher/scorer agents. [Current AGENTS.md](https://github.com/ai-job-search-dev/ai-job-search/blob/9078cad68fb3847f41b9ee3657998a1ab555c1d1/AGENTS.md)

| Workflow | Current reference | CareerKit repair and remaining boundary |
|---|---|---|
| Fresh discovery and interruption | The scraper pools multiple terms, deduplicates results, records provenance and can use web search when a portal fails. | A new batch searches its selected provider, gives the run a new ID and saves each source outcome. Resuming and parking a job are explicit. CareerKit uses permissioned public sources. |
| Ranking context cost | The rank command calls a state helper that selects a bounded set of candidates, separates failed fetches from closed jobs and returns compact records. | The batch and compact rank commands keep full postings, candidate facts and scoring inputs on disk. The user can request the detailed assessment for a selected ID. |
| Review and export | A separate Claude reviewer checks source facts, company research and presentation. The apply command includes document and page-count checks. | CareerKit binds claims to candidate facts, binds approval to a package version and verifies the exported files. Native independent review remains important for writing quality. |
| Tracking and reporting | CSV and JSON stores, canonical job keys, application archives and a deterministic HTML report helper. | SQLite keeps package versions, status history and receipt records. Reconciliation of older live batches distinguishes a portal receipt, a sent email, an ambiguous attempt and a parked job. |
| Browser and verification | The inspected commands cover fetch, preparation, review and recording. We found no durable per-application OTP reservation in the inspected workflow. | Optional Chromium inspects form controls. A SQLite event reserves one request/use per application and the candidate handles employer verification. Dynamic portal support depends on the employer. |
| Portals and document quality | Community portal packages, custom LaTeX templates, layout checks, research and stage-specific guidance offer broader customization. | Three built-in sources, extractable PDF and editable Markdown. Regional coverage, advanced typography and independent evidence about writing quality remain open gaps. |

Inspected the current [scraper](https://github.com/ai-job-search-dev/ai-job-search/blob/9078cad68fb3847f41b9ee3657998a1ab555c1d1/.claude/skills/job-scraper/SKILL.md), [ranking contract](https://github.com/ai-job-search-dev/ai-job-search/blob/9078cad68fb3847f41b9ee3657998a1ab555c1d1/.claude/commands/rank.md), [application workflow](https://github.com/ai-job-search-dev/ai-job-search/blob/9078cad68fb3847f41b9ee3657998a1ab555c1d1/.claude/commands/apply.md), [security model](https://github.com/ai-job-search-dev/ai-job-search/blob/9078cad68fb3847f41b9ee3657998a1ab555c1d1/SECURITY.md) and [test inventory](https://github.com/ai-job-search-dev/ai-job-search/tree/9078cad68fb3847f41b9ee3657998a1ab555c1d1/tests). This comparison uses source inspection. CareerKit's live benchmark and test results measure CareerKit only.

### Product assessment

I rate CareerKit **7/10 for a Codex user preparing real applications**. This is an engineering judgment about the complete user journey. Evidence tracing, versioned approval, recoverable state and PDF validation work across the live sample. Discovery still needs manual intervention. Six of 26 real postings yielded no extracted requirements, 13 scored zero, and the 26 packages produced seven different résumé bodies. Employer verification and proof of delivery remain employer-specific. [Live benchmark](live-validation-current.md)

The earlier audit estimated **8.5/10 for the reference workflow** on the breadth of its discovery, writing and review guidance. The same audit's later CareerKit engineering score of about 8.5 used a different rubric. No current head-to-head trial has measured both products on these 26 postings. The strongest grounds for raising the product rating would be a better recall rate on human-labelled strong matches, a blind comparison of final letters and résumés, and demonstrated recovery through more live employer forms. [Historical scoring rubric](path-to-9.5.md) · [Gap register and repair plan](comprehensive-audit-and-plan.md)

## Historical baseline (November 1)

The [README](https://github.com/ai-job-search-dev/ai-job-search/blob/7f01d752516d955a694271f75ee5534bc344873a/README.md) describes a mature personal workflow: document/pasted-CV/interview onboarding; discovery and deduplication; batch ranking; tailored CVs and letters; a separate reviewer; PDF compilation, extraction and layout checks; interview preparation; outcome archives and follow-up drafts; offline reports; optional Gmail and Notion workflows; profile enrichment and upskilling; and custom templates/providers. Preserve its emphasis on truthful claims, explicit gaps, review before sending, provenance, and the exact materials used for each application.

The reference is **not devoid of Codex support**. Its [AGENTS.md](https://github.com/ai-job-search-dev/ai-job-search/blob/7f01d752516d955a694271f75ee5534bc344873a/AGENTS.md) explicitly supports Codex through a thin pointer to canonical `.claude` documents. Six portable portal skills already live in `.agents/skills/`: `jobindex-search`, `jobnet-search`, `jobbank-search`, `jobdanmark-search`, `linkedin-search`, and `freehire-search`. Their CLI programs can run independently of Claude. The README also directs other-agent users to AGENTS.md and community adaptations.

However, portable discovery is different from a native end-to-end experience. Setup, apply, rank, interview, outcome and extensions remain Markdown command specifications under `.claude/commands/`, with `$ARGUMENTS`, named Claude agent dispatch and Claude tool names. Core methodology and personalized facts live in `.claude/skills/job-application-assistant/` and `CLAUDE.md`. Claude permissions, read-only subagents and grants are configured under `.claude/settings.json` and `.claude/agents/`; these are not portable enforcement mechanisms. Portal frontmatter also includes runtime-specific fields such as `context: fork` and `allowed-tools`, whose semantics should not be assumed in Codex.

## Architecture and dependencies

This is primarily a prompt/workspace framework, with deterministic helper scripts added around fragile operations, rather than an installable domain application:

| Layer | Current implementation |
|---|---|
| Candidate facts | Personalized Markdown across `CLAUDE.md`, profile references and master CV; setup cross-checks and asks for confirmation |
| Orchestration | Claude commands, three principal skills and named posting-fetcher, posting-scorer and application-reviewer agents |
| Discovery | Bun/TypeScript portal CLIs, portable skill wrappers, `job_scraper/seen_jobs.json` |
| Matching | Model-assigned dimension scores plus deterministic state/filter/weight handling in `tools/rank_state.py` |
| Tracking | `job_search_tracker.csv`, JSON discovery state, Markdown outcomes and per-application file archives |
| Documents | LaTeX CV and cover templates; LuaLaTeX and XeLaTeX; optional custom toolchains |
| Verification | Python `verify_pdf.py`, `verify_layout.py`, posting guards, permissions/install guards, workflow-contract tests |
| Reporting/integrations | Agent-written offline HTML; optional Gmail connector and official Notion MCP workflows |

The documented baseline is Python 3.10+, Bun and a LaTeX distribution. Portal dependencies vary: several use `@bunli/core`, `@bunli/utils` and Zod; HTML parsers use `node-html-parser`; LinkedIn and freehire advertise no runtime dependencies. Development uses TypeScript and Bun types. Optional Python tools use PyYAML, pypdf and openpyxl. PDF extraction prefers pypdf with Poppler fallback; geometric layout checks require Poppler bounding boxes. There is no unified Python package/lockfile or SQLite repository layer in the inspected tree.

## Workflow details worth preserving

**Onboarding.** `.claude/commands/setup.md` offers documents-folder ingestion, a single pasted/mentioned CV, or an interview. It merges sources, asks follow-ups and confirms results. `/apply` requires newly confirmed facts to be written back so later reviews do not silently lose them. This is an important product invariant; CareerKit should implement it with evidence identifiers and approval state rather than several mutable prose sources.

**Application generation.** `.claude/commands/apply.md` fetches/sanitizes a posting, evaluates fit, asks before drafting, drafts both documents, dispatches an independent reviewer, revises, compiles, inspects and records a `drafted` tracker row. The factual audit uses the profile, master CV and CLAUDE.md, not earlier tailored resumes as new evidence. Stock page expectations are two CV pages and one letter page; custom template registration can override defaults. Requirement coverage and honest gaps are explicit. PDF checks include actual extractable text, contact details, section text, page counts, reading order and layout. CareerKit should keep this scrutiny without requiring TeX or imposing a universal page count.

**Ranking.** `04-job-evaluation.md` defines technical, experience, behavioral and career dimensions, with location/logistics and eligibility/language gates. `rank_state.py` calculates weighted totals (30%, 25%, 15%, 30%), rounding and bands; it also selects candidates, performs expiry sweeps, persists strengths/gaps, and distinguishes unreachable from expired postings with bounded retries. Thus final arithmetic already has a deterministic foundation; the dimension assessments still come from the model. CareerKit's improvement is reproducible saved inputs, evidence links, explicit unknown treatment and configurable preferences, not merely adding a number.

**Providers.** Jobnet uses an API, Jobbank RSS, Jobdanmark API search, Jobindex page parsing, freehire public JSON APIs, and LinkedIn guest-page parsing. Geographic coverage is broader than Denmark: freehire and LinkedIn skills are international, while four sources focus on Denmark. The LinkedIn skill itself warns that automated access conflicts with platform terms. CareerKit must not carry that provider forward; a documented public ATS feed is a safer initial scope. Provider implementations include timeouts, retry/backoff, normalization, invisible-text cleanup and mocked parser tests.

**Tracking.** `/outcome` stores canonical CSV statuses (`drafted`, `applied`, `interview`, `offer`, `hired`, `rejected`, `no_response`, `offer_declined`, `withdrawn`), dated notes, stages and archived submitted files. The archive has a separate outcome vocabulary. `/html-report` builds an offline searchable report, escapes imported strings, excludes drafts from submitted metrics, and uses stage history for funnel counts. Follow-ups are drafts and are capped; Gmail updates require approval. Preserve the distinction between draft creation and actual submission.

## Security and testing

The [security policy](https://github.com/ai-job-search-dev/ai-job-search/blob/7f01d752516d955a694271f75ee5534bc344873a/SECURITY.md) candidly describes instruction-level defenses and their limits. Existing controls include scoped Claude tool grants, read-only fetch/review agents, no shipped hooks, installer lifecycle-script checks, personal-data ignore checks, and a deterministic posting integrity gate. `posting_guard.py` removes hidden HTML and invisible characters, reports instruction-shaped content and mixed scripts, and keeps removed excerpts out of archives. `fetch_page.py` is GET-only, bounds time/size/redirects, checks robots policy for redirect targets and refuses output inside the reference repo. Inspection did not find private-address resolution/pinning in that fetch helper; CareerKit needs an explicit SSRF boundary, not just scheme checking.

Privacy remains an architectural opportunity: the README and setup warn that profile setup modifies **tracked files** and public forks can expose them. Ignoring generated archives does not solve tracked profile privacy. CareerKit should keep all runtime state in user-specific storage outside the checkout, with deliberate export/backup/deletion and no secret access or silent uploads. Local-first storage also does not mean that text shared with a hosted coding assistant remains on-device; explain that distinction.

The reference has substantial automated coverage, not merely prompts: Python unittest suites cover state helpers, URL/fetch behavior, robots, Unicode, CSV safety, security guards, PDF/layout logic, salary tools and command contracts. Bun fixtures/mocks exercise portal parsing, flags, timeouts and retries. Some workflow tests assert Markdown invariants rather than execute an agent conversation; these cannot establish full behavioral correctness. GitHub Actions tests Python 3.10–3.14, a Windows leg, portal typechecks/tests, two TeX environments, skill lint and security checks. Live portal requests are intentionally excluded. This analysis did not run that upstream suite.

## Feature parity and deliberate differences

“CareerKit direction” describes the requested product scope, not a test result. See CareerKit's README and progress log for implemented and verified status.

| Capability | Reference snapshot | CareerKit direction |
|---|---|---|
| Codex discovery | AGENTS.md plus six portable search skills | Six native career workflow skills and deterministic CLI |
| Onboarding | Documents/paste/interview via Claude | PDF/DOCX/Markdown/paste plus Codex interview; structured versioned profile |
| Verified facts | Prompt audit against prose sources | Approval state and per-claim evidence links |
| Search | Six real portal connectors | One permitted public source first; extensible interface |
| URL/pasted posting | Implemented with fallback | Preserve; bounded fetch and SSRF defense |
| Deduplication | Canonical job keys and JSON state | Persistent normalized identity and SQLite uniqueness |
| Explainable ranking | Model dimensions; deterministic weighting/gates | Saved reproducible evidence and missing-data rules |
| Draft/review/revise | Separate Claude reviewer | Native supported reviewer or explicit separate review stage |
| Resume and letter | LaTeX plus PDF | Editable Markdown plus text-layer PDF without TeX |
| PDF verification | Extraction, page count, geometric checks | Extraction/completeness/page checks; configurable length |
| Application tracking | CSV plus Markdown/JSON archives | SQLite migrations, history, document versions and exports |
| Offline report | Agent-generated HTML | Deterministic escaped offline HTML |
| Interview preparation | Research, stage-specific prep, mock interviews | Evidence-grounded native skill and saved prep pack |
| Salary data | Optional external spreadsheet/index lookup | Explicit known salary fields/currency; no inferred conversion |
| Gmail/Notion | Optional workflows already present | Deferred; no v1 messaging or hosted integrations |
| Custom templates/providers | Agent-generated registration workflows | Explicit interfaces; audited additions, no auto-install |
| Upskilling/public enrichment | Existing workflows | Deferred beyond reliable application workflow |
| Runtime privacy | Repo-local; some personal files tracked | User data directory; source/runtime boundary by design |

## Prioritized opportunities and attribution

1. Make the first useful evaluation reachable with one imported resume and posting, without Bun, TeX or another model account.
2. Replace multiple personalized Markdown sources and agent-edited CSV with validated models, transactions, migrations and evidence-linked immutable snapshots.
3. Make approvals and review revisions durable. Revoking or changing evidence must invalidate stale application grounding.
4. Separate deterministic eligibility and arithmetic from semantic judgments; do not equate unknown requirements with a confirmed match or rejection.
5. Preserve document-quality checks while allowing locale, paper size and length preferences; test Unicode and ATS extraction.
6. Keep connectors independently testable, prohibit unapproved scraping, and exercise SSRF, redirects, malicious content and exports with mocks.

The reference's root [MIT license](https://github.com/ai-job-search-dev/ai-job-search/blob/7f01d752516d955a694271f75ee5534bc344873a/LICENSE) names Copyright (c) 2026 Mads Lorentzen. Reusing copies or substantial portions requires preserving that copyright and permission notice. This analysis and CareerKit's original implementation can use their own MIT license; inspiration alone is credited here. If future work copies code, prompts, fonts or templates, audit each asset's license and include its required notices rather than assuming the root license covers bundled third-party assets.
