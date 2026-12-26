# From job discovery to confirmed applications

Reviewed 26 December 2026. This comparison uses upstream documentation, source
code and tests. The upstream results are self-reported. We did not run other
projects against employers or send candidate data.

## Where the workflow stopped

In the original [batch command](https://github.com/sdivyanshu90/CareerKit/blob/8494571/src/careerkit/batches.py),
`--count` limits the review queue. After screening, the command prints a shortlist
and asks the user to pick a job. A request for 100 submissions could therefore
end with 100 selections and zero attempts. The [portal workflow](browser.md)
can fill and submit a reviewed form, but needs the exact application, export,
field mapping and confirmation rule for one requisition. A search result supplies
none of those approvals.

## How other projects handle the handoff

| Project | Observed workflow | Lesson for CareerKit |
| --- | --- | --- |
| [AI Job Search](https://github.com/ai-job-search-dev/ai-job-search#how-apply-works) | Ranking hands a selection to a drafter and reviewer. The documented apply workflow ends with inspected PDFs and a checklist. | Keep the independent review. Give a submission request a distinct next step after export. |
| [AIHawk](https://github.com/feder-cr/Jobs_Applier_AI_Agent#how-it-works) | Checks whether some postings are open before launching a browser. Its [implementation](https://github.com/feder-cr/Jobs_Applier_AI_Agent/blob/5684a4c53dbb0ba78a7c62ad9d15d2abca2b0d00/src/aihawk/apply.py#L54-L96) distinguishes missing answers, blocked pages, failed uploads and silent responses after clicks. | Save a specific reason per job and move on. Keep CareerKit's separate per-job authorization and populated-form confirmation. |
| [Apply Desk](https://github.com/SpaceCypher/apply-desk#modes) | Review mode waits for approval. Its [browser tests](https://github.com/SpaceCypher/apply-desk/blob/1b76076fea48c50ab5fd4b95854c989af1cf3c79/worker/lib/invariants.test.mjs#L67-L119) exercise rejected approval, stale controls and a surprising confirmation after clicking Continue. | A possible write needs reconciliation. Preserve the attempt across restarts and prevent duplicate submission even when the response is inconclusive. |

AIHawk's [site-by-site notes](https://github.com/feder-cr/Jobs_Applier_AI_Agent/blob/5684a4c53dbb0ba78a7c62ad9d15d2abca2b0d00/docs/sites.md)
describe a Workable click that remained pending and several tests on sandbox
boards. That evidence supports measuring form completion and acknowledgement
separately. It cannot establish an employer acceptance rate for CareerKit.

## What a public job feed can do

Greenhouse permits public posting reads and requires a Job Board API key for
application creation. Lever exposes an `applyUrl` for each posting and requires
an administrator-issued key for its application API. Use the employer's hosted
form where permitted. Preserve its exact requisition URL, inspect required
questions and stop on unsupported login or anti-bot challenges.
[Greenhouse authentication](https://docs.greenhouse.io/job-board.html#authentication)
· [Lever application API](https://github.com/lever/postings-api#apply-to-a-job-posting)

## Priorities and how to measure them

1. **Connect a submission goal to the next job.** Start with fresh, eligible
   matches and prepare the first reviewable package. Recover the next required
   action from saved state after each interruption. Show the reason when the
   pool runs out. A second source should replenish the same goal.
2. **Make form planning cheaper.** Start with tested layouts for one employer
   board at a time. Suggest exact matches to approved facts and verified exports.
   Leave ambiguous answers, consent and missing evidence for the candidate.
   Revalidate destinations and controls before filling. Uploading a file can
   disclose personal data before the final click.
3. **Count once per new requisition.** Report queued, waiting for review,
   attempted, acknowledged, uncertain, blocked and confirmed separately. Count
   toward the target only when the candidate supplies employer confirmation.
   Respect outstanding attempts when filling the remaining slots. A timeout
   after a click must survive restart without a second click.
4. **Test the entire path.** Run a fictional 100-role queue with duplicate
   postings, a closed listing, an unsupported form, a changed field, a rejected
   approval, a timeout after clicking and multiple receipts for one job. Measure
   how many reach each stage, how many need answers, time per completed review
   and duplicate writes. Require zero unapproved or duplicate writes. Keep
   fixture results separate from live employer evidence.

## What the implementation checks established

| Check | Result | Evidence boundary |
| --- | --- | --- |
| Fresh 100-role campaign | 103 fictional provider rows, 102 distinct roles. One parked and one withdrawn. The queue reached 100 unique receipt-backed roles after reopening storage at each step. | Simulated candidate confirmations. Zero browser submissions in this queue test. |
| Browser, CLI and database together | One intercepted POST contained the reviewed PDF digest and the expected name and email. A repeat attempt produced zero additional requests. The count changed from zero to one only after receipt entry. | Chromium, a fictional HTTPS employer and a scripted candidate. |
| Public application links | Cin7 returned 10 Lever postings and Linear returned 30 Ashby postings, all with separate application links. One inspected Lever form contained five required employer questions beyond contact fields. | Read-only check on 26 December 2026. An application link alone says nothing about form completion or delivery. |

Reproduce the queue and browser tests from the checkout with the [browser
dependencies](browser.md) installed. The tests isolate all candidate state
and intercept provider and employer traffic.

```bash
uv run pytest -q tests/test_campaign.py
CAREERKIT_TEST_CHROMIUM=1 uv run --extra browser pytest -q tests/test_campaign_chromium.py
```

The next evaluation should measure how often a saved URL reaches an actual
form, how many required fields still need a candidate answer, and how often
an approved attempt produces a candidate-supplied employer receipt. Start with
separate Lever, Greenhouse and Ashby samples. Keep closed roles, challenges,
custom widgets and cross-origin redirects in the denominator. These checks
have yet to establish a live submission rate.
