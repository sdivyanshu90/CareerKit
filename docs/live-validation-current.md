# Live engineering-job benchmark, 28 November 2026

CareerKit retrieved the same 26 active engineering requisitions twice through the public Greenhouse API. Before the repair it extracted zero required qualifications from all 26. After the repair it extracted 175 required items across 20 postings. Six descriptions still need manual structuring. A successful retrieval means the employer listed the requisition and its detail endpoint returned a description at the recorded time. Openings can change. [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html)

## How the test worked

The collector queried 14 employer indexes, filtered for India or Indian city names and engineering job titles, and favored early-career titles while spreading reads across boards. Thirteen employers contributed to the sample. Each row has a distinct board and requisition ID. Both collection runs completed without a failed index or detail read. The baseline ran at 06:48:03–06:48:43 UTC and the final collection at 06:50:45–06:51:42 UTC. The sample includes experienced roles useful for testing gaps and one internship. Suitability and freshness for an individual applicant require separate review.

The offline phase used an existing privately saved, approved profile based on the supplied résumé. The collector has no profile argument. The evaluator used the same profile and default weights in both runs. Several preference dimensions had no comparable values. No individual scores, contact details, private project descriptions or application materials appear in this report.

| Measurement | Before | After |
| --- | ---: | ---: |
| Postings with literal HTML entities in place of tags | 26 | 0 |
| Postings with extracted required qualifications | 0 | 20 |
| Extracted required items | 0 | 175 |
| Distinct fit scores | 1 | 13 |
| Score range | 0–0 | 0–6.12 |
| Postings scoring zero | 26 | 13 |
| Distinct résumé bodies produced | 1 | 7 |
| Reproducible evaluations, duplicate imports recognized | 26/26 each | 26/26 each |
| Drafts passing deterministic grounding review | 26/26 | 26/26 |
| Watermarked draft PDFs passing text, section, layout and page checks | 52/52 | 52/52 |
| Unapproved exports rejected | 26/26 | 26/26 |
| Persisted packages recovered on reopening | 26/26 | 26/26 |
| Opportunities recovered after SQLite backup and restore | 26 | 26 |
| External submissions by the benchmark | 0 | 0 |

All 26 final scores matched when replayed in a separate process through `career jobs rank --summary`. Every résumé was two pages and every letter one page. A passing grounding check establishes consistency with the approved evidence your profile contains. Human review of relevance and writing quality remains necessary.

### Document replay at 07:14 UTC

All 26 original résumé drafts repeated the applicant's contact details in Portfolio. The PDF import had retained phone and email annotations as links. After the contact-handling repair, an offline replay used the same saved postings and profile in a fresh private directory. Independent text extraction from every rendered résumé PDF and inspection of all 26 editable Markdown copies found the email and phone exactly once, under Contact. Portfolio retained web links in every package. None contained a contact URI or a repeated contact value in Portfolio.

The replay produced 26 grounded packages and 52 valid PDFs. All 26 scores and requirement counts matched the previous run, seven distinct résumé bodies remained, and backup/restore recovered every opportunity. Each unapproved export was blocked. This replay sent no applications.

## Failures and repairs

- **Escaped Greenhouse HTML.** The connector received a JSON string containing escaped HTML. The structure detector inspected the string before decoding it. Literal tags then appeared in the posting, and required headings and bullets disappeared. The importer now recognizes a fully encoded fragment and parses the decoded structure once. Literal HTML keeps escaped examples intact.
- **Hidden HTML.** Nested invisible elements could crash normalization. Hidden text could also enter structured requirements even when absent from the visible description. Both views now use the same sanitized tree. Tests exercise both raw and encoded input.
- **Partial board failures.** A malformed row previously aborted an entire ATS board search. Mixed feeds now retain valid rows and emit an aggregate skipped count. An invalid feed or a nonempty feed containing only malformed records still produces a manual-import error. Lever normalization now includes the provider's separate qualification and responsibility lists. These feed failure cases and the Lever change have mocked regression coverage. The live sample used Greenhouse. [Lever Postings API](https://github.com/lever/postings-api)
- **Benchmark fidelity.** The previous harness always reparsed the saved plain description, discarding structure captured by a current provider. The collector marks fresh snapshots for direct replay. Historical snapshots continue to exercise plain-text reparsing. Failures before a package is saved now appear in the final summary.
- **Remaining gaps.** Heading variants, mixed prose and dense unlabelled bullets still produce missing or coarse requirements. Some descriptions contain company boilerplate or multiple geographic claims. Six normalized records flagged a location conflict. Hard eligibility, hands-on qualifications and source freshness must be reviewed before application. Thirteen final scores were zero, so a convenient score threshold could still discard viable roles. The next improvement should be measured on human-labelled eligibility and requirement spans, including the six empty rows below.

## Reproduce on a fresh private directory

Run from the checkout after `uv sync --locked`. Set `PROFILE` to the local JSON for an already reviewed profile and `RUN` to a new, private path outside every Git checkout. The live collector writes an incremental manifest and fails if the target directory already exists. An interrupted collection leaves the completed postings and error records for inspection. Replay saved snapshots locally to compare matching versions against the same listings.

```bash
export PROFILE="/private/path/approved-profile.json"
export RUN="/private/path/new-live-run"
uv run python tools/collect_live_benchmark.py \
  --board connectwise --board twilio --board smartsheet --board gitlab \
  --board scopely --board commvault --board deepintent --board nexla \
  --board instalilyai --board saucelabs --board zenoti --board prodigal \
  --board hackerrank --board greenlandinvestmentmanagement \
  --location India --location Bengaluru --location Bangalore --location Pune \
  --location Hyderabad --location Gurugram --location Chennai --location Mumbai \
  --count 26 "$RUN/snapshots"
uv run python tools/benchmark_snapshots.py "$RUN/snapshots" "$PROFILE" "$RUN/results"
CAREERKIT_HOME="$RUN/results/state" uv run career jobs rank --summary
```

## Public requisitions

| Employer | Posting | Extracted required items |
| --- | --- | ---: |
| ConnectWise | [Software Test Engineer I](https://job-boards.greenhouse.io/connectwise/jobs/4731656005) | 0 |
| DeepIntent | [Software Engineer](https://job-boards.greenhouse.io/deepintent/jobs/6241728004) | 11 |
| GitLab | [Applied AI Engineer, Enterprise AI](https://job-boards.greenhouse.io/gitlab/jobs/8940982002) | 1 |
| Greenland Investment Management | [Software Development Engineer](https://job-boards.greenhouse.io/greenlandinvestmentmanagement/jobs/5364104008) | 8 |
| HackerRank Careers | [Forward Deployed Engineer](https://job-boards.greenhouse.io/hackerrank/jobs/7461142) | 5 |
| Nexla | [Software Engineer, API(Python)](https://job-boards.greenhouse.io/nexla/jobs/4727753005) | 6 |
| Prodigal | [Applied AI Engineer](https://job-boards.greenhouse.io/prodigal/jobs/5073194007) | 5 |
| Sauce Labs Inc. | [Software Engineer](https://job-boards.greenhouse.io/saucelabs/jobs/8185664) | 6 |
| Smartsheet | [AI ML Ops Software Engineer (Bangalore Hybrid)](https://job-boards.greenhouse.io/smartsheet/jobs/8232492) | 10 |
| Twilio | [Machine Learning Engineer (L3)](https://job-boards.greenhouse.io/twilio/jobs/8258587) | 11 |
| ConnectWise | [Software Engineer II](https://job-boards.greenhouse.io/connectwise/jobs/4752770005) | 0 |
| DeepIntent | [Software Engineer - Data](https://job-boards.greenhouse.io/deepintent/jobs/5987259004) | 11 |
| GitLab | [Intermediate Backend Engineer , Security Factory](https://job-boards.greenhouse.io/gitlab/jobs/8890971002) | 5 |
| HackerRank Careers | [Software Development Engineer Intern](https://job-boards.greenhouse.io/hackerrank/jobs/8229735) | 0 |
| Prodigal | [Forward Deployed Engineer - AI Agents](https://job-boards.greenhouse.io/prodigal/jobs/5260510007) | 5 |
| Smartsheet | [Software Engineer - Databricks](https://job-boards.greenhouse.io/smartsheet/jobs/8418847) | 13 |
| ConnectWise | [Software Test Engineer II (Python OR Ruby)](https://job-boards.greenhouse.io/connectwise/jobs/4725590005) | 17 |
| GitLab | [Intermediate Backend Engineer, India](https://job-boards.greenhouse.io/gitlab/jobs/8775507002) | 6 |
| HackerRank Careers | [Software Development Engineer in Test II](https://job-boards.greenhouse.io/hackerrank/jobs/8155938) | 13 |
| Prodigal | [Forward Deployed Engineer - AI Agents](https://job-boards.greenhouse.io/prodigal/jobs/5261059007) | 5 |
| Smartsheet | [Software Engineer - Full Stack](https://job-boards.greenhouse.io/smartsheet/jobs/8317352) | 0 |
| ConnectWise | [Software Test Engineer II-2](https://job-boards.greenhouse.io/connectwise/jobs/4725592005) | 0 |
| GitLab | [Software Engineer, Delivery : Release](https://job-boards.greenhouse.io/gitlab/jobs/8916232002) | 8 |
| Commvault | [Principal Engineer- Backend](https://job-boards.greenhouse.io/commvault/jobs/5484909008) | 8 |
| Scopely | [Principal Software Engineer (Unity) - WWE Champions](https://job-boards.greenhouse.io/scopely/jobs/5347405008) | 21 |
| Zenoti | [Lead Engineer - Full Stack (AI)](https://job-boards.greenhouse.io/zenoti/jobs/7825552003) | 0 |
