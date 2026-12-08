# Live-job benchmark — 2026-11-02

## Verdict

**The infrastructure passed this run; automatic ranking and tailoring failed the
real-world usefulness check.** These are 25 live employer postings, not invented
job descriptions. Zero submissions were made. No candidate package approvals were
recorded. Do not interpret a zero score as evidence that the candidate is unqualified.

## Method and privacy

Fetched public Greenhouse listing endpoints and individual posting endpoints from
six verified employer boards on 2026-11-02, through CareerKit's SSRF-protected fetcher.
Selected up to five engineering/research roles per board with India locations or a
Global Remote label. This is a convenience sample, not an unbiased market benchmark
or a shortlist of roles the candidate should apply for. Seniority, actual geography,
and employer eligibility requirements still need review. One Global Remote listing
explicitly says Brazil in its body; listing labels alone cannot establish eligibility.

Re-imported the user's actual supplied resume: 39 extracted facts. Compared the 27
redacted professional facts previously approved for the isolated demo with that fresh
import: all 27 texts matched exactly. Reused those facts only in isolated benchmark
state; did not grant new approvals or use a production candidate profile. Contact
information remains excluded. Employer postings, candidate evidence, drafts and
review details are stored privately outside the source checkout. Automated regression
fixtures remain fictional. The removed video is no longer linked or present in the
current source tree; older local Git commits retain their historical contents.

## Measured results

| Check | Result |
| --- | --- |
| Live posting retrieval | 25/25; six employers; zero retrieval failures |
| Baseline structured required-section coverage | 2/25 |
| Coverage after parser repair, same saved descriptions | 25/25 |
| Draft packages generated and grounded | 25/25 |
| PDF renderer QA | 50/50 valid; 2-page resumes, 1-page letters |
| Exact extracted text, sections, page limits, baseline geometry | 50/50 passed |
| Reproducible evaluation and duplicate detection | 25/25 each |
| Reopened database / package and history persistence | 25/25 |
| Unapproved production export correctly blocked | 25/25 |
| Backup restored opportunities | 25/25 |
| Separate CLI processes (25 rankings, list, report, doctor) | 28/28 exit successfully |
| Distinct resume bodies | **1 across 25 jobs: tailoring failure** |
| Distinct evidence selections in cover letters | **1 across 25 jobs: tailoring failure** |
| Fit scores | **All 0: ranking usefulness failure** |
| Employer submissions / candidate package approvals | **0 / 0** |

The PDFs are visibly marked UNAPPROVED BENCHMARK DRAFT and were made through the
renderer for QA, not through an approved application export. The real export guard
was exercised separately and rejected each unapproved package. A representative
resume first page was rasterized and inspected: readable, no visible overlap or
clipping. This is not visual inspection of all 75 PDF pages. The offline report was
generated from all 25 opportunities; browser interaction was not rerun for this dataset.

## Repairs and unresolved findings

Fixed conservative ATS parsing for common qualification/preference headings,
paragraph requirements, nested technical subsection headings, and curly apostrophes.
Preserve each bullet's full sentence rather than splitting comma-separated clauses,
which could misrepresent alternatives or experience qualifiers. Added fictional
regression tests. Coverage means nonempty required fields, **not independently proven
complete/correct extraction**. Independent review still found policy boilerplate and duties misclassified as
requirements. Nonstandard headings and section boundaries need manual correction;
nonempty extraction is not a full parser acceptance pass.

Independent review of all 25 packages found full-sentence requirements receive no
exact-match score credit. Partial evidence is visible but contributes no points; unknown
preferences contribute none either. This collapses ranking to zero for this dataset.
Default drafting consequently retains the same 27 facts and letter evidence, including
a bare employer heading. Grounding checks establish unchanged approved wording, not
relevance, eligibility, persuasive writing, or application readiness. Interview files
are preparation scaffolds; they do not constitute sourced company research.

Highest-value fixes: preserve full requirements while adding inspectable semantic
requirement-to-evidence mappings; support reviewed partial credit with reproducible
weights; select job-specific evidence and exclude context-only headings from letter
claims; validate location/body contradictions and experience requirements. Rerun this
saved corpus after those changes, with independent per-role reviews. Do not optimize
scores by dropping difficult requirements.

## Reproduction and retained evidence

`tools/benchmark_snapshots.py SNAPSHOT_DIRECTORY PROFILE_JSON OUTPUT_DIRECTORY`
executes offline QA on a manifest of saved normalized live postings, with an already
approved benchmark-only profile and a fresh private output directory. Run through
`uv run python`; the tool makes no network requests, approves nothing and submits
nothing. The manifest's `jobs` array contains `path` entries pointing to Job JSON.
Outputs include per-job package/review JSON, Markdown, watermarked PDFs, interview
scaffolds, results, SQLite state/backup/restore and offline report. Resume/profile and
snapshot paths must be private; this harness is an operator/developer tool, not an
untrusted-manifest importer. Source availability will change after the retrieval date.

Validation after repair: **161 pytest tests passed**, Ruff lint and format checks
passed. Network access was real during collection; automated tests mock services.

## Public source index

Only public employer metadata and extraction counts are included here. Detailed
candidate-specific evidence and review findings are private.

| Employer | Posting | Required items after repair |
| --- | --- | --- |
| Turing | [Forward-Deployed AI Engineer](https://job-boards.greenhouse.io/turing/jobs/6192725004) | 6 |
| Turing | [Forward-Deployed AI Engineer](https://job-boards.greenhouse.io/turing/jobs/6192729004) | 6 |
| Turing | [Senior DevOps & Infrastructure Engineer](https://job-boards.greenhouse.io/turing/jobs/6218247004) | 5 |
| Turing | [Senior Full-Stack Engineer - Enterprise AI](https://job-boards.greenhouse.io/turing/jobs/6235517004) | 2 |
| Turing | [Software Engineer](https://job-boards.greenhouse.io/turing/jobs/6115695004) | 7 |
| Sauce Labs Inc. | [AI Architect](https://job-boards.greenhouse.io/saucelabs/jobs/7096532) | 11 |
| Sauce Labs Inc. | [Software Engineer](https://job-boards.greenhouse.io/saucelabs/jobs/8185664) | 5 |
| Sauce Labs Inc. | [Software Engineer (Python/Go, Infrastructure)](https://job-boards.greenhouse.io/saucelabs/jobs/8303361) | 25 |
| Commvault | [Data Engineer](https://job-boards.greenhouse.io/commvault/jobs/5444879008) | 7 |
| Commvault | [Senior Data Engineer](https://job-boards.greenhouse.io/commvault/jobs/5444882008) | 8 |
| Commvault | [Senior DLP Engineer](https://job-boards.greenhouse.io/commvault/jobs/5452670008) | 10 |
| Commvault | [Senior Engineer](https://job-boards.greenhouse.io/commvault/jobs/5347807008) | 12 |
| Commvault | [Senior Engineer - C++ (with Cloud)](https://job-boards.greenhouse.io/commvault/jobs/5426179008) | 10 |
| Graviton Research Capital LLP | [Application Reliability Engineer](https://job-boards.greenhouse.io/gravitonresearchcapital/jobs/8781321002) | 7 |
| Graviton Research Capital LLP | [Data Center Engineer](https://job-boards.greenhouse.io/gravitonresearchcapital/jobs/8620641002) | 7 |
| Graviton Research Capital LLP | [Machine Learning Researcher](https://job-boards.greenhouse.io/gravitonresearchcapital/jobs/8456543002) | 5 |
| Graviton Research Capital LLP | [Quantitative Researcher](https://job-boards.greenhouse.io/gravitonresearchcapital/jobs/4004918002) | 7 |
| Graviton Research Capital LLP | [Software Engineer](https://job-boards.greenhouse.io/gravitonresearchcapital/jobs/5099344002) | 11 |
| Nexla | [Customer Engineer](https://job-boards.greenhouse.io/nexla/jobs/4746440005) | 6 |
| Nexla | [Software Engineer, API(Python)](https://job-boards.greenhouse.io/nexla/jobs/4727753005) | 6 |
| Zscaler | [Information Security Engineer (Thick Client Testing / Harness / VAPT)](https://job-boards.greenhouse.io/zscaler/jobs/5261565007) | 6 |
| Zscaler | [Product Support Engineer III](https://job-boards.greenhouse.io/zscaler/jobs/5263567007) | 6 |
| Zscaler | [Product Support Engineer III - ZIA/ZPA](https://job-boards.greenhouse.io/zscaler/jobs/5263573007) | 6 |
| Zscaler | [Senior Services Architect](https://job-boards.greenhouse.io/zscaler/jobs/5210715007) | 4 |
| Zscaler | [Software Development Engineer - Java + Distributed Systems](https://job-boards.greenhouse.io/zscaler/jobs/5261571007) | 6 |
