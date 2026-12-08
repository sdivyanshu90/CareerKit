# Deep audit: matching, requirements and applications

2026-11-09. Read-only production audit of current `models.py`, `matching.py`,
`applications.py`, `jobs.py`, relevant CLI approval code, and the existing failure
register/live benchmark reports. Only fictional inputs and temporary state were used.
No production files changed, no real profile read, no employer requests or submissions.

Executable evidence:
- `/tmp/careerkit-deep-audit-matching.py`
- `/tmp/careerkit-deep-audit-matching-results.json`
- `/tmp/careerkit-approval-race-repro.py`

Both scripts ran successfully with `.venv/bin/python`. This audit did not rerun the
full suite or independently repeat the historical real-data benchmarks.

## Verdict

Infrastructure correctness and claim-text identity do not establish useful ranking,
role-specific tailoring, or informed approval. The existing F01–F09 product defects
remain visible in the code; additional focused reproductions below expose errors the
current exact-match/negation heuristics and approval flow do not cover. Raising score
values or adding heading aliases would not resolve these systematically.

Severity convention: P1 blocks trustworthy recommendation/application readiness;
P2 is substantial quality/reliability work. Proven means executed in the fictional
scripts above; inspection means a contract/code gap without an executed failure.

## Additional proven findings

### D01 — P1 — Approval can attach to an unseen replacement draft

Location: `cli.application_approve`, `applications.approve_review`.

Reproduction: prepare and deterministically review package v1 containing Python and
Rust. Invoke interactive `applications approve`. During its confirmation callback,
create and review v2 containing only Python, then confirm. CLI displays v1, exits 0,
and saves the human approval on v2. The print/confirmation function reads a package,
while `approve_review` independently reloads the latest package after confirmation.
This violates approval of the exact displayed version. It is a concurrency defect,
not a need for malicious file access.

Repair: capture expected version and digest before presentation. Require both in the
approval API; transactionally check current package/dependency versions and insert
approval. A changed package should require new presentation and confirmation.
Acceptance: interleave draft creation during confirmation and assert rejection with
zero approval for the replacement; unchanged version approves successfully. Cover
programmatic `--yes` consumers with explicit expected-version/digest support as well.

### D02 — P1 — Alias tags bypass negative qualification handling

Location: `matching.fact_supports`, `matching.supports`.

Approved fact `I have never used JS.` with alias tag `JavaScript` returns a full match
for requirement `JavaScript`. The requirement is absent literally, so the implementation
appends it to the fact text. After the period it becomes a fresh positive clause;
the actual denial no longer scopes over the generated alias text.

Repair: store reviewed aliases/mappings as relations to the original evidence span,
including polarity. Do not create a synthetic positive sentence to validate a tag.
Acceptance: denied JS cannot meet JavaScript even with the alias; positive JS evidence
can map to JavaScript; ambiguous mappings stay unresolved and earn no full credit.

### D03 — P1 — Positive accomplishments are rejected by broad negation words

Location: `matching.supports`.

Both `Built machine learning systems in Python.` and `Built Python services without
downtime.` yield missing/unverified for Python. The words `learning` and `without`
are treated as qualification denial anywhere in a sentence. This especially harms
AI/ML users, one of the target audiences.

Repair: typed evidence mappings and scoped polarity/modifiers, with a conservative
reviewable fallback. Avoid an ever-growing global blacklist of words.
Acceptance: these positive cases support Python; `learning Python` alone does not
establish production proficiency; actual negative experience earns no qualification
credit. Preserve uncertainty about depth/tenure independently of basic skill presence.

### D04 — P1 — Wrapped requirement drops its continuation and next bullet silently

Location: `jobs.parse_job`.

Input:

```
Engineer
Requirements
- Experience building services in Python and
  SQL databases.
- Linux
```

Output required list contains only `Experience building services in Python and`.
SQL and Linux disappear from the structured requirements; warnings contain only the
standard untrusted-content notice. This is a concrete additional F04 case.

Repair: preserve block/list membership and line continuation before interpreting
qualification semantics. Every unclassified source span needs an explicit unresolved
record instead of silently ending the section.
Acceptance: one complete Python/SQL qualification plus Linux survives; a following
policy/benefits section still terminates requirements correctly. Include HTML list
items with nested spans and multiline plain text in the same corpus.

### D05 — P1 — Requirement report claims coverage by excluded application evidence

Location: `applications.draft`, `applications.review`.

Profile has approved Python and Rust facts; select only Python for a Rust role. Resume
contains Python only, but package evaluation lists Rust as a strong match using the
unselected fact. Review passes and improvements contain no Rust omission, just the
fixed generic review instruction. The evaluation correctly describes the profile,
but it is not a requirement-to-application-evidence coverage report.

Repair: retain profile fit and add a distinct document-coverage report mapping each
requirement to actual resume/letter claim IDs and source facts. Review must explicitly
flag relevant approved evidence omitted from the package.
Acceptance: the example may retain profile fit, but must show Rust absent from the
application and require deliberate review of that omission. Selecting Rust resolves
coverage without fabricating new experience.

### D06 — P1 — Matching trusts an approved child with unapproved parent context

Location: `matching.evaluate` versus `applications.draft`.

An approved `Built Python systems` achievement with `parent_id` pointing to an
unapproved employment record produces a strong Python match. Drafting correctly
requires parent approval; scoring and drafting therefore disagree on usable evidence.

Repair: share one approved-evidence closure across matching, drafting, and review.
Unapproved/revoked ancestors make contextual facts unresolved until confirmed.
Acceptance: revoke or leave a parent unapproved; descendants must not earn strong
matches. Standalone approved skills without parent dependencies remain usable.

### D07 — P1 — Hard location accepts a different city by word containment

Location: `matching.evaluate` location checks; `models.Preferences`/`Job.location`.

Hard location preference `York` accepts a posting location `New York`, with no
conflict. Word-boundary phrase matching cannot establish geographic identity.

Repair: structured geographic entities, country/region scope, eligible work countries,
and reviewed ambiguity; retain original source strings. Avoid substring eligibility.
Acceptance: York UK and New York US differ; remote arrangements do not imply global
eligibility; same-named towns and uncertain metadata stay unresolved.

### D08 — P2 — Repeated requirements arbitrarily increase fit score

Location: `matching.evaluate` requirement aggregation; `models.Job.required`.

With only approved Python, required `[Python, Rust]` scores 17.5. Repeating Python nine
times plus Rust scores 31.5. There is no added qualification or evidence: duplication
changes the within-dimension weights. Duplicate source sections and combined markup
can cause this without intentional manipulation.

Repair: canonical requirement identity with original source occurrence tracking;
deduplicate before weighting. Distinct proficiency/tenure requirements must remain
distinct components rather than being collapsed by keyword alone.
Acceptance: repeated identical requirements leave fit unchanged; explicit different
proficiency or tenure clauses retain distinct meaning and reproducible weights.

### D09 — P2 — Seniority preference earns experience-looking points without evidence

Location: `matching.evaluate` seniority dimension.

A profile with zero facts but desired seniority `senior` earns all 10 seniority points
for a job labeled senior. This behavior is documented as preference alignment, so it
is not an undisclosed arithmetic bug. It does not satisfy the original requirement to
consider demonstrated seniority and responsibilities (existing F06).

Repair: name preference alignment separately; evaluate qualifying tenure/scope against
approved structured employment evidence. Do not infer a candidate's capability from
what role they desire.
Acceptance: desired seniority alone cannot establish qualification; overlapping jobs,
academic work, career changes, and unclear dates remain correctly distinguished.

### D10 — P2 — Cover letter repeats context as a standalone achievement

Location: `applications.draft` top-four evidence selection.

A parent employer heading and Python child produce two bullets: the contextualized
achievement followed by the same bare employer heading. Existing F03 remains
reproduced on a minimal two-fact profile.

Repair: context-only facts should enrich achievement claims, not compete for letter
slots. Select evidence by reviewed requirement coverage, preserve qualifiers, and
record editorial review separately from exact text validation.
Acceptance: no standalone heading masquerades as an achievement; distinct target roles
lead to materially different relevant evidence and truthful role-specific explanation.

## Other inspection gaps and limits

- `Job` retains raw strings, not typed qualification components, source offsets,
  modality groups, alternative degree/experience paths, domain tenure or country rules.
  `Profile` likewise has no confirmed structured employment dates. General eligibility
  cannot be derived reliably from these contracts (F04–F06).
- `applications.review` checks regenerated output identity and current dependency
  equality. Its `human_checks` array names grammar, relevance and presentation checks;
  it does not execute or record their outcomes. Warnings do not block candidate approval.
  Do not advertise deterministic `passed` as independent editorial acceptance.
- No separate reviewed semantic-mapping entity exists. Candidate tags are the only
  manual bridge from source facts to synonymous requirement phrases, and cannot
  capture partial support, level, duration, modality, rationale, or uncertainty.
- Unknown extraction is not propagated as structured unresolved qualification coverage.
  Removing ambiguous mandatory wording from normalized requirements can make the
  denominator appear easier even though a warning preserves raw text.
- Top-level source/provenance strings are useful but are not claim-level source spans
  with content hashes. Exact-string grounding establishes identity, not verified truth.
- Generic paragraph skills under a recognized heading (e.g. HTML paragraphs `Python`,
  `SQL`) yield no requirements. This was also executed; it reinforces F04 and is less
  severe than silent partial extraction because the empty-requirements warning appears.

## Coherent repair sequence and acceptance gates

1. Fix D01 consent binding immediately; it is independent of semantic work.
2. Introduce versioned source blocks and qualification components: required/preferred,
   type, source span/hash, polarity, proficiency, tenure, all/any alternatives,
   unresolved status and review history. Stop losing uncertain source content.
3. Add candidate-reviewed employment/education and evidence mappings with fact IDs,
   component IDs, support state, scope, rationale and dependency hashes. Codex can
   propose mappings inside the existing session; deterministic validation must retain
   user control and never approve invented facts.
4. Compute explainable score from saved reviewed components, with explicit observed
   coverage/unknowns and hard constraints separate from preferences. Define replay by
   algorithm version. Test both false positives and false negatives; higher average
   scores alone are not an acceptance criterion.
5. Build role-specific evidence selection plus separate document coverage. Preserve
   context/chronology; exclude context-only facts from letter achievement slots. Add
   structured editorial-review findings and a new exact-package approval after revision.
6. Reuse the frozen benchmark corpus for before/after comparisons without modifying
   baseline snapshots. Add stratified fictional cases for component truth, ambiguity,
   negation, aliases, chronology, geography and omitted document evidence. Report
   ranking differentiation, mapping precision/recall, unsupported-claim rate, coverage
   and independent editorial outcomes separately from CLI/PDF infrastructure success.

Known historical evidence: F01/F02/F03 produced zero useful ranking distinction and
identical application bodies across the documented 25/24-posting runs. That remains
reported evidence from repository documents, not a fresh live retest in this audit.
