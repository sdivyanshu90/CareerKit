# Validation record

Implementation environment: Linux x86_64, Python 3.12.15, uv 0.13.6, Codex CLI 0.166.0.
All candidate fixtures are fictional. Tests mock external services.

## Executed

- Initial dependency installation and lock creation with `uv sync`.
- Fresh environment `uv sync --locked --offline` using the populated package cache.
- `uv build --offline`: source distribution and wheel built successfully.
- Installed the wheel over the fresh locked dependency environment; checked that imports
  resolve from site-packages, not the source editable install. Doctor exercised packaged
  template/font/PDF readiness.
- `ruff check .`, `ruff format --check .`, and `pytest -q` (final counts recorded in
  PROGRESS.md). Tests include profile/schema validation; PDF/DOCX/Markdown edge cases;
  unapproved/changed facts; normalization/dedup; scoring reproducibility, missing data,
  hard constraints and bad weights; claim tampering; review/version gates; complete PDF
  extraction, Unicode, page limits and layout; SQLite restart, transactions and schema
  versions; malicious content, DNS rebinding/private addresses, redirects and size limits;
  CLI workflow, reports, backup/restore and symlink deletion guards; skill metadata/references.
- CLI integration: fictional import → inspection/approval → job import → rank → draft →
  review → approval → Markdown/PDF export → applied status → report → backup/restore.
- Read-only live Greenhouse public board smoke on 2026-11-01: `GreenhouseProvider().search('greenhouse')`
  returned 19 postings, all with descriptions. No profile was sent and no application
  was submitted. Initial sandbox DNS denial was retried with network permission.
- Ephemeral read-only Codex 0.166.0 metadata discovery: the actual CLI listed all six
  career-* skills. The prompt prohibited file/tool access, so this verifies discovery,
  not execution of a complete skill workflow or independent reviewer behavior.
- Skill-creator's validation utility accepted all six skill manifests.
- Dependency metadata inspected: direct dependencies MIT/BSD; ReportLab's installed
  font license is present. Reference license inspected; no upstream code/assets copied.

## Remaining manual checks and limits

- Full candidate interaction in authenticated Codex CLI and IDE, including consent
  behavior, natural-language skill selection and independent reviewer delegation.
- Visual inspection of generated application PDFs and the offline HTML report in a
  desktop browser. Text/geometry/HTML escaping are automated; aesthetics are not proven.
- macOS/Windows and Python 3.11/3.13 execution. CI is configured, not claimed as run.
- Complex scripts, RTL shaping, font embedding rights and country-specific hiring norms.
- Real-world document parser fuzzing, accessibility/ATS vendor interoperability, concurrency
  and adversarial semantic paraphrase evaluations. v0.1 should be treated as a working MVP.
- Greenhouse employer boards vary; one live request is not a guarantee of source coverage,
  continued availability or future API stability. Generic-page imports are tested with mocks.

## Follow-up acceptance audit (2026-11-02)

The current suite has **159 passing tests**, with Ruff lint/format passing. New tests
cover import structure/links/context, negative evidence, stale reviews, atomic exports,
provider normalization, backup/restore protections, concurrency, schema-v1-to-v2 migration,
and CLI commands. Locked sync and wheel/sdist builds pass. Fictional PDFs were rasterized
and visually inspected; Chromium verified report search, no page errors and no external
HTTP(S) requests. Explicit Codex career-apply loading/interpretation was exercised.
See acceptance-audit.md and PROGRESS.md for scope; macOS/Windows/IDE execution remains
unverified. Earlier counts and manual visual/browser limitations above are historical.


## Receipt-ledger and restore validation (2026-11-09)

- Full suite: **264 passed**, `ruff check .` and `ruff format --check .` pass on Linux
  x86_64, Python 3.12.15. Counts are higher than the earlier 159/192 records because the
  F01-F09 repair set and the receipt/restore tests are now present.
- Receipt tests are fictional and cover public-HTTPS URL canonicalization, rejection of
  credentials/private hosts/non-443 ports, screenshot hashing and symlink rejection,
  duplicate `(job_id,sha256)` evidence, stage transition from ready to applied, no
  downgrade from later stages, report/JSON evidence labels, CLI add/list/remove/filter
  round trips, and removal journaling without storing the evidence value.
- Restore tests cover every declared schema v1-v4, migration of a staging copy to v4,
  declared-v3 backups missing `job_revisions`, forged receipt job/package references,
  triggers, existing sidecars, partial files and atomic non-publication on failure.
- Posting-guard tests cover `hidden`, `aria-hidden="true"`, inline
  `display:none`/`visibility:hidden` and common visually-hidden classes; hidden-only
  postings fail closed as empty.
- No network submission, employer contact, credential access or real candidate receipt
  was used. A recorded receipt means candidate-supplied evidence passed local shape/hash
  validation; it is not independent employer verification.

## Consent, matching and interview validation (2026-11-09)

- Full suite: **289 passed**, `ruff check .` and `ruff format --check .` pass on Linux
  x86_64, Python 3.12.15.
- N01: interleaving tests create a newer package between display and confirmation; the
  older displayed version is approved, the unseen package is not, and no approval row
  is written for it.
- N06: revoking a parent fact invalidates descendants in matching, drafting and
  interview; a child with its own approval flag is still unusable below a revoked
  parent.
- N17: regeneration creates `prep-v2.md` and leaves the existing `notes.md` byte-for-byte
  unchanged.
- N02/N03: a denied fact with a matching alias tag earns no strong or partial credit;
  `machine learning` and `without downtime` remain positive context; `Learning Python`
  and aspirational phrasings remain negative. All evidence is fictional.
- N07: `York` matches `York, UK` but not `New York, NY`; `New York` matches
  `New York City, NY`; `Bengaluru Rural` does not match `Bengaluru, Karnataka`.

## Matching and extraction repairs (2026-11-09, second batch)

- Full suite: **301 passed**; `ruff check .` and `ruff format --check .` pass.
- N04: marker restart after a trailing connector merges into the wrap
  (`...Python and` + `- SQL databases.`); plain-paragraph wraps join the previous
  incomplete item; ambiguous lines become explicit review warnings — inputs with a
  recognized Benefits heading still terminate the requirements section. Verified with
  tests covering all four wrap families.
- N05: `draft(...)` emits `document_coverage` restricted to the rendered document's
  claims; a Rust requirement evaluated after selecting only Python reads
  `missing or unverified` in the document report while the profile evaluation still
  describes the approved profile. `review()` flags the omission for deliberate
  review; selecting Rust resolves it. No synthetic experience is created.
- N08: two and nine repeats of an identical requirement score 17.5 both; rows record
  `occurrences` and an uncertainty notes the singleton weighting.
- N21: `evaluate(weights=42)` raises ValueError. N22: quoted and unquoted charsets
  decode; `charset=krash-jis` and invalid UTF-8 bytes fail closed with actionable
  errors.
- G06: seniority points with zero facts still award 10.0 alignment points, and the
  result now carries an uncertainty naming them preference alignment, not evidence
  of responsibility.

## Assessment contract validation (2026-11-09, G04/G05)

- Full suite: **309 passed**; `ruff check .` and `ruff format --check .` pass.
- G05 math: a posting with no requirements section but a comparable seniority
  preference shows completeness 0.5 with the single gap "required requirements";
  adding an unverified "5+ years" requirement names `qualification: ...` as a gap and
  lowers completeness; a posting with a requirements section and no preferences is
  1.0 with no gaps. Evidence points and preference points are separated and the
  weighted score arithmetic is untouched.
- G04 contract: `applications assessment save` stores the evaluate() result bound to
  profile/job/weights digests; `verify` returns verified only when nothing changed,
  recomputation is byte-equal and the contract digest is intact. Editing the posting
  or approving a new fact produces explicit "changed; save a new assessment" states;
  tampering with the stored contract returns "contract tampered"; legacy evaluation
  rows are distinguished and never verified as contracts.
- No schema version change: the contract lives in the existing evaluations table as
  typed envelope rows, so v1-v4 restore semantics are unchanged. The saved score is
  not a hiring-probability claim and not external verification.

## Provenance and document validation (2026-11-09)

- Full suite: **320 passed**; `ruff check .` and `ruff format --check .` pass.
- DOCX: body traversal is order-faithful (paragraph/table interleaving preserved);
  hyperlink `w:hyperlink@r:id` targets resolve from package relationships and pass
  the same public-scheme filter as PDF links; no network access occurs.
- Evidence coordinates: sources line numbers count the original file (blank lines
  preserved), joined wraps record `lines A-B`, and each import stores one
  `SourceDocument` with the SHA-256 of the exact provided text and line count.
- Typed records: `EmploymentRecord` (employment/education) entries are derived from
  dated heading lines only; reversed ranges and same-kind overlapping ranges emit
  chronology warnings. Records never alter scores and are not approvals.
- PDF: malformed annotation objects are skipped without crash; custom fonts that
  cannot be parsed produce actionable ValueErrors with atomic cleanup intact;
  decomposed input is NFC-normalized before glyph checks.
- Validation of fused words: `DataScience` fails against expected `Data Science`,
  while genuine multi-fragment wraps of a single long word re-join and pass;
  glyph runs extending past the right page edge are detected by measurement.

## Frozen benchmark rerun and re-score (2026-11-09)

- Rerun `tools/benchmark_snapshots.py` against the frozen 24-posting snapshot with
  the current tree into a fresh private output directory: **24 packages, 0 failures,
  10 nonzero scores, 8 resume variants, every resume PDF structurally valid
  (`valid: true`), 0 approvals, 0 submissions**. `score_reproducible` and
  `deduplicated` flags are present on all rows. No snapshot, no baseline and no
  live application data was modified; output stayed under the private benchmark share.
- Same-day audit probes still reproduce fixed outcomes (dedupe 17.5/17.5, document
  coverage, negated alias, wrapped requirements, unapproved ancestors).
- Dated re-score after the campaign: internal engineering estimate ≈7.5/10
  (raw weighted 7.6) — see docs/path-to-9.5.md section 1. The 9.5 target remains
  blocked by evidence-type gates: held-out labeled ranking, human tailoring review,
  the ≥500-document grounding run, blind comparative preference (F20) and the host
  matrix (F19). No rasterizer is installed in this environment, so today's visual
  review of regenerated PDFs was not possible; the visual evidence for the Documents
  area remains the historical rasterized review, supplemented by today's
  structural validations.

## Audit re-confirmation (2026-11-09)

- Full suite: **289 passed**; `ruff check .` and `ruff format --check .` pass.
- P1 coverage: all 25 P1 rows of docs/audit-gap-register.csv now map to a shipped
  repair, an open phase, or a documented indirect cover (G06 via F06). See
  docs/path-to-9.5.md section 4.2.1. Previously the remediation list named only 18 of
  the 25; the seven G-row P1s (G01/G02/G04/G05/G06/G07/G08) were absent.
- Claim spot-checks use file/line and test evidence, not doc assertions: N01 bind
  (`storage.approve_package`), N06 consumers (`matching`/`applications`/`interview`),
  N17 (`cli` prep-vN/notes.md), N19/N20 (v1-v4 restore tests), G16 receipts
  (test_receipts.py), hidden guard (test_jobs_security.py), N02/N03/N07
  (test_matching_applications_audit.py).
- Nothing requiring outside verification (competitor comparison, held-out labels,
  host matrix) was claimed done. Those gates remain open by design.

## Iteration-three validation (2026-11-09, G04/G07/F07/F16/F18)

- Full suite: **328 passed**; `ruff check .` and `ruff format --check .` pass.
- Mappings: an unapproved mapping earns nothing; an approved full mapping
  satisfies the mapped phrase only through the fact's own positive tokens and
  never overrides denial ("Never used JS." stays unverified); a partial mapping
  produces zero credit plus a named uncertainty; document-scoped evaluation
  excludes mapped facts that the rendered document does not include.
- Paraphrases: numeric drift, control characters and oversized rewrites are
  rejected deterministically at add and at approve; letters render approved
  paraphrases only; claims link source text, displayed text and fact id;
  `review()` opens an editorial finding for every paraphrased claim; revoking
  the fact or importing a correction resets approvals (cascade).
- Documents: employer/project groups render as `###` sub-headings with verified
  achievement bullets beneath them; the 24-posting frozen rerun rendered 47
  such groups with all PDFs valid.
- Manifests: each export directory writes `manifest.json` hashing package,
  PDFs, markdown, evidence, review and validation artifacts;
  `applications verify-export` reports verified state and provable byte
  tampering. Manifest files never include their own hash.
- Interview: regenerated prep includes a research record distinguishing SOURCE
  FACT entries (dated citation required) from HYPOTHESIS entries.
- Dated re-score after iteration three: ≈7.8/10 internal engineering estimate
  (raw 7.85), per docs/path-to-9.5.md §1. Still not a market ranking.

## Iteration-four validation (2026-11-09, visual, grounding, ranking, providers)

- Full suite: **334 passed**; `ruff check .` and `ruff format --check .` pass.
- **Visual review (same-day):** regenerated benchmark documents were rasterized
  (isolated temp tool, no repo dependency change) and inspected: the resume page
  renders typed employer groups (F07) with clean margins, no clipping or glyph
  corruption, and an honest unapproved-draft watermark; the cover letter carries
  the same numbers as sourced facts (extractive fidelity confirmed visually).
- **Grounding run (≥500 documents):** a new all-fictional stress harness
  (`tools/grounding_corpus.py`) generates 500 profile/posting pairs (1000
  documents) and verifies each rendered claim against approved evidence: every
  displayed claim is linked to an approved source fact, every document number
  appears in source facts (header digits excluded by construction), and sampled
  PDFs pass text validation. Result: **0 unsupported claims, 0 review failures,
  0 other issues** across the run, stored privately with the benchmark share.
- **Ranking harness:** `tools/ranking_eval.py` plus `precision_at_k`/`ndcg_at_k`
  metrics with hand-verified cases (P@5=1.0, nDCG@10=1.0 on the
  construction-labeled fictional pool). Labels here are construction-defined,
  not human judgments; the metric functions are independent of the scorer.
- **G11:** second lawful provider `LeverProvider` (public JSON boards,
  GET-only, no auth), CLI `jobs search --provider lever`, normalization tests.
- **G12:** HTTP 429 surfaces the provider's `Retry-After` explicitly (no
  auto-retry), and a reusable `RateGate` (monotonic-clock tested) spaces board
  listings at least one second apart.
- **G17:** the offline report gains an explicit follow-up queue for due or
  overdue dates, labeled as a local reminder — never an automatic contact.

## Real-corpus validation (2026-11-09, read-only)

- The operator granted read-only access to independently validate stored state.
  Validation ran against a **copy** of the real tracker database (SELECT-only;
  production files were never opened for writing, and nothing was submitted,
  approved or downloaded).
- `tools/validate_real_corpus.py` re-parsed **133 real postings** across six real
  employer boards (Turing 24, HighRadius 47, Twilio 38, Druva 13, Zenoti 8,
  Nexla 3): 309 stored structured requirements → **627 re-derived** by the
  current tree, no regression on 132/133. The single differing import is an
  honesty improvement: one stored snapshot had promoted an exclusion sentence
  ("candidates whose experience is limited ... will not be a fit") into
  `required`; the current tree retains that span as an explicit review warning
  instead of an invented mandatory requirement. Counts and identifiers only;
  no posting bodies left private storage.
- **G10:** unchanged re-imports now record a separare `re-checked` freshness
  event (details in the event journal) while content snapshots, approvals and
  dependency digests are untouched; a regression test proves a saved assessment
  contract replays as `verified` across a freshness-only re-check.

## Independent-rater validation (2026-11-09, operator-approved amendment)

- **Protocol amendment:** the operator directed the use of an independent LLM
  rater, `opencode-go/deepseek-v4.1-flash` (OpenCode Go), replacing the
  originally proposed human labeling for the ranking and tailoring gates. This
  is forked evidence: a different model, given only the fictional inputs,
  without scorer outputs or internals. Disclosed as non-human; re-rating by
  humans remains preferable and any published claim must keep this disclosure.
- **Held-out labeled set:** `tools/heldout_generator.py` froze 12 postings x 3
  profiles (36 pairs) with explicit posting text. A first label round was
  **discarded** because the rater prompt diverged from the frozen manifest;
  the deployed round shows the manifest-true text and all 36 labels carry
  grounded reasons (transcripts privately stored with the benchmark share).
- **Ranking gate (amended protocol): PASS.** Ordering produced by the CareerKit
  scorer, labels judged independently: mean **nDCG@10 = 0.9853** (0.956/1.000/
  1.000), mean **P@5 = 1.0** (threshold: any positive relevance), mean
  **r-precision = 0.8333** (threshold: label ≥2; the P0 case requires the
  unevidenced "Experience building Python services" clause for label 2, so
  top-2 precision is honestly 0.5 there). All thresholds ≥0.8.
- **Tailoring gate (amended protocol): PASS.** Engine-valid samples scored
  **relevance 5.0, clarity 5.0, grounding 5.0** (n=3); four adversarial decoys
  (invented team size, invented 2x Rust metric, duplicated bullet, role
  mismatch) were **4/4 flagged** by the rater — the fabrication detector works.
- **F16 remainder shipped:** `Store.backup` now archives the private
  `applications/` export tree beside the SQLite backup with a SHA-256 manifest;
  `restore_backup` verifies every hash fail-closed (tampering test) and
  publishes only verified artifacts. DB-only restores keep working unchanged.
- Full suite after the batch: **338 passed**; `ruff check .` and
  `ruff format --check .` pass. Dated re-score recorded in
  docs/path-to-9.5.md §1: ≈8.5/10 (raw 8.455) with the amendment disclosures.

## Blind comparison and host matrix (2026-11-09)

- **F20 blind pairwise comparison: EXECUTED AND LOST — no superiority claim.**
  Comparator: CareerKit's deterministic output versus a **reference-instruction
  proxy** (DeepSeek V4 Pro generating from the reference repository's own style
  rules: no em-dashes, no filler, demonstrate-don't-state, 3-block letter,
  headline formula; disclosed as a proxy because the reference product itself is
  an agent+LaTeX workflow infeasible to run locally). Identical fictional inputs,
  seeded blind mask recorded privately; rater = DeepSeek V4.1 Flash (independent
  of the generator model). Result: proxy preferred in 3/3 pairs (share 0.0,
  gate needs ≥65%). Rater reasons: the proxy letters connect specific facts to
  the role's own terms (relevance 3→5), while CareerKit's letters stay
  extractive and generic ("I am applying for..."). CareerKit keeps grounding 5/5
  on two pairs but loses the narrative. **Product conclusions (now in the fix
  queue): grounded role-connected letter narratives and tailored headlines are
  the next repairs; until then NO comparative-quality claim may be made.** The
  rater ALSO flagged the proxy in one pair for mild specialization overreach —
  recorded as-is.
- **F19 host matrix (executed, not CI-inferred):**
  1. Linux native CPython 3.12.15: 338 passed.
  2. Linux native CPython 3.14.4 (fresh venv, PyPI deps): 338 passed.
  3. Docker Debian python:3.11-slim (CPython 3.11): 338 passed.
  4. Docker Alpine 3.20 (musl, CPython 3.12): 338 passed.
  Complexity-script/glyph checks run in-suite on every host.
  macOS/Windows and IDE hosts remain genuinely unavailable in this environment
  and stay disclosed as unexecuted.
- Full suite afterwards: **338 passed**; `ruff check .` and `ruff format --check .` pass.

## F20 re-run after the narrative repair (2026-11-09, v2 letters)

- The grounded narrative repair shipped before this re-run: matched-term
  headline, requirement reflection in the opening, and requirement-tagged
  bullets ("For SQL: …") built purely from matched distinctive tokens and
  verbatim evidence (injection-safe; no new claims; casing sourced from the
  requirement text itself).
- Verification before the re-run: 338 tests passed; grounding corpus re-run
  (500 pairs / 1000 documents: 0 unsupported, 0 review failures); frozen
  benchmark rerun 3: 24 packages, 0 failures into a fresh private directory.
- Blind A/B v2 (same proxy comparator, new seeded mask, same judge): CareerKit
  still lost the preference 0/3 (all "slight"), but the measurable movement is
  recorded: S1 relevance 3→4; the grounding advantage flipped two proxy pairs
  from 5 to 4 while CareerKit letters keep grounding 5.0; the rater's remaining
  complaints are precision-guided for the next repair: "exact but templated",
  "minimal and repetitive" — i.e. a grounded Profile statement on the CV and a
  richer requirement-tagged metric breakdown in letters (multi-bullet metric
  splits from verbatim fact clauses, each guard-checked like a paraphrase).
- Gate remains FAILED (no comparative claim). Score held at ≈8.5 — the
  comparative evidence is honest and the improvement is a fix-queue item.

## Iteration nine (2026-11-10): Profile statement, metric splits, third blind run

- Shipped: grounded Profile statement (`profile_statement`) rendered on the
  resume and stored as a package field with fact-id traceability; statement
  composition uses DOCUMENT facts (N05-consistent: no composition whose backing
  facts the document excludes), group-head employer preference, numeric
  no-invention subset guard, and metric-split letter bullets ("For SQL: …" plus
  the verbatim continuation clause).
- Verification: **342 passed** (4 new regressions: statement grounding/trace,
  absence path, metric split with numeric subsetting, review equality);
  grounding corpus v4 (500 pairs / 1000 docs: 0 unsupported, 0 review
  failures); frozen benchmark rerun 4: 24 packages, 0 failures (fresh dir).
- **Third blind A/B (same disclosed proxy and judge, new mask): CareerKit 0/3
  preference again — gate still FAILED.** Ratings moved again (S1 relevance
  3→4→5 for proxy vs CareerKit 3→4, S3 2→3), but two precise regressions were
  recorded by the rater: stilted/fragmented template phrasing (clarity 4.0 →
  3.0) and, most importantly, **S2 exposed a structural honesty-vs-completeness
  trade-off: the role-specific default selection produced a near-phenomenal
  honest but near-empty document ("drops the experience entirely"), while the
  proxy presents the whole approved profile narratively.**
- Recorded next design (evidence-driven): evidence-complete documents — render
  all effective approved facts, keep selection for the coverage report only —
  plus de-duplicated "For SQL results:" tag repetition; then a fourth blind
  run. Score held at ≈8.5; no comparative claim.

## Fifth blind run (2026-11-10, v5 letters with evidence-complete resumes)

- Shipped in this iteration: evidence-complete resumes (every effective approved
  fact renders; selection governs emphasis and letter emphasis only), skill
  facts no longer restate themselves as letter evidence, and achievements are a
  tagged result clause plus an untagged verbatim continuation.
- Verification: **342 passed**; grounding corpus v6 (1000 docs, 0 unsupported);
  frozen benchmark rerun 6: 24 packages, 0 failures.
- Weak-match fallback: letters that match nothing render the full approved
  evidence verbatim (never empty).
- **Fifth blind A/B: CareerKit still 0/3 preference (all moderate) — gate
  FAILED — but the trajectory is monotone on judgment quality:** CareerKit
  grounding is now **5.0/5.0 across pairs (proxy: 4.33)** and relevance rose to
  its best **3.33** (2.67 → 3.0 → 2.33 → 3.33). The single remaining loss
  driver named by the rater is presentation: the split continuation
  "fragments one bullet across two lines" (clarity 3.0 vs proxy 5.0).
- Iteration-eleven fix (recorded): merge the split continuation into one
  coherent sentence per bullet (gerund transform "cut" -> "cutting" passes the
  paraphrase guards: no new tokens or numbers), then the sixth blind run.

## Sixth blind run (2026-11-10, v6 gerund-merged letters)

- v6 merged the split clauses into one coherent gerund-connected bullet
  ("Built X, cutting Y") with the morphological derivation documented as an
  approved transform class (no token added that is not derived from the fact's
  own verb; numbers verbatim).
- Verification: **342 passed**; grounding v7 (1000 docs, 0 unsupported);
  benchmark rerun 7: 24/0.
- Sixth blind run: CareerKit **0/3 preference** (proxy 3/3, mean ratings
  CareerKit 3.0/3.0/4.67 vs proxy 3.33/4.0/5.0). Two runs of deterministic
  template tuning (v5 two-bullet, v6 gerund merge) moved nothing; the gap is
  prose composition quality, which extractive templates cannot close while
  staying claim-faithful.
- **Recorded conclusion and next design:** the remaining comparative headroom
  lives in the G07 approved-paraphrase pipeline — Codex proposes role-connected
  paraphrases, the candidate approves them per fact (guards active), and
  letters render approved prose. Deterministic-default letters stay as the
  extractive fallback. Fresh benchmarking of real postings continues offline
  only; applications are never submitted by tooling (standing contract).

## freehire discovery + fresh-batch pipeline (2026-11-14)

- `FreehireProvider` shipped behind the same provider interface as Greenhouse
  and Lever, honouring the freehire agent contract: facets first with canonical
  value validation, `meta.ignored_params` treated as a hard failure (an ignored
  filter silently returns the whole catalogue), `X-RateLimit-*` budget respected
  before a request, and an identifying User-Agent. Account features are never
  used; the provider only reads the public catalogue.
- Catalogue hardening (all with regressions): mojibake repair and control-character
  stripping, malformed rows dropped (blob-length title/company), and
  `parse_job` now ignores over-long metadata lines with a warning instead of
  crashing an import (a posting could previously abort an import with a long
  `Company:` line).
- The November 14 run used `tools/freehire_scout.py` to filter and check listings,
  `tools/prepare_batch.py` to prepare per-role kits and `tools/apply_batch.py` as
  the batch entry point. Its former receipt writer copied free-text confirmations
  into a per-job ledger.
- Live run (2026-11-14): 384 fresh candidates swept from the catalogue; 16 live
  links, 14 human-attemptable pages, 3 stale URLs dropped, 1 no-apply-flow dropped;
  exactly 30 level-true roles prepared with tailored packages and fill sheets in
  `target30-new/fresh-batch-1/packages/` (0/30 applied — the operator submits and
  the confirmation is then recorded).
- Suite after the batch: **349 passed**; `ruff check .` and
  `ruff format --check .` pass.

## Fresh discovery, one-use verification and compact output (November 28, 2026)

The 26-role live benchmark has public source links, before-and-after counts and a reproduction procedure. [Read the measured results](live-validation-current.md).

A full rank of those 26 private postings emitted 1,567,403 UTF-8 bytes with the input snapshots. Compact mode returned the same 26 scores in 6,745 bytes. The top five took 1,283 bytes. These are measured CLI output sizes. Model token counts depend on the tokenizer and the rest of the conversation.

On Linux, the locked browser extra installed in a fresh Python 3.12 environment. A separate agent exercised the fictional candidate journey through 53 CLI invocations. It checked consent refusal and approval, PDFs, receipt tracking, interview notes, report generation, backup, restore and deletion. Codex CLI 0.172.0 reported all six repository skills from the root and a subdirectory in an offline discovery test. [Codex host verification](codex.md)

The README and CI run `uv run pytest -q` from the checkout. This command was exercised in a clean Linux/Python 3.12 environment with `PYTHONPATH` unset. The pytest configuration includes the checkout root so the executable can collect tests for utilities in `tools/`.

The former free-text receipt writer counted a note about viewing a fictional posting as an employer confirmation. Its compatibility entry point now directs callers to `uv run career applications receipt add --help`. A regression exercises the old arguments against a fictional ledger and checks that its bytes and file list stay intact. Historical free-text entries need the original employer evidence to substantiate a confirmation.

The Chromium integration uses a local fictional form and an isolated browser. An independent public, read-only smoke test identified 19 controls on a live employer form. Employer-controlled redirects, dynamic forms, human challenges and verification delivery still need the candidate's browser. A portal interaction without a definitive receipt remains uncertain. [Browser usage](browser.md)

The final Linux Python 3.12 run on 28 November used the locked browser extra and sandboxed Chromium. All **431 tests passed**, including real rendering and shared-careers-page identity regressions. Ruff lint and format checks passed across 103 files. Both the wheel and source distribution built offline. The recovery branch records the corresponding working tree. These results apply to the tested Linux environment.
