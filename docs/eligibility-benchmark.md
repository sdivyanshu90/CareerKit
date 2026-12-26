# India geographic routing benchmark

Collection date: 2026-12-08. Candidate-free public posting data only. The benchmark
uses the public Greenhouse GET feeds through CareerKit's bounded fetcher; no profile,
application documents, credentials or submission endpoints are involved.

## Method

Fresh requests retrieved 31 Turing, 12 Sauce Labs and 56 Commvault postings (99 total).
A fourth board, Canonical, exceeded the fetch size cap and was excluded without
bypassing that cap. Sandbox DNS denial was resolved with permission for the public
read-only requests. From the three successful boards, an auditor selected 26 cases
covering explicit India locations, locations stated only in the description, foreign
remote restrictions, incidental India mentions, and ambiguous remote listings.

The auditor froze 11 eligible, 13 ineligible and 2 unknown labels **before invoking
`india_route`**. Labels, source URLs, reasons and normalized snapshot hashes are in
`tools/benchmarks/eligibility-labels.json`. Complete public posting snapshots remain
outside the repository under `/tmp/careerkit-eligibility-benchmark`; no real candidate
data was used. This is a deliberately stratified convenience sample, not a random
sample of the job market or an estimate of user application success.

Here eligible means an explicit India geographic work route exists. It does not
establish citizenship/work authorization, current city residence, skills, seniority,
compensation suitability, or willingness to relocate. For example, two India roles
require current residence in a named city and office attendance. Ineligible labels
mean a specified foreign work location without an India route in the posting. The
product may conservatively call those unknown when sponsorship or relocation has
not been established. Unknown labels mean the posting lacks clear country evidence.

## Initial frozen-corpus result

The explicit baseline is **gate off**: all fetched postings enter the shortlist. It
is not the old semantic fit scorer and does not assign candidate qualification scores.
The new shortlist admits only `status == eligible`; both ineligible and unknown wait
outside the automatic shortlist. Binary shortlist performance and three-way label
agreement are separate measurements.

| Metric | Gate off | Initial gate | Updated gate, frozen snapshots |
|---|---:|---:|---:|
| Postings admitted | 26 | 8 | 9 |
| Correct India routes admitted | 11 | 8 | 9 |
| Admitted without a labeled India route | 15 | 0 | 0 |
| Eligible precision | 42.3% | 100% | 100% |
| Eligible recall | 100% | 72.7% | 81.8% |
| India routes missed | 0 | 3 | 2 |
| Binary shortlist accuracy | 42.3% | 88.5% | 92.3% |
| Three-way status agreement | 42.3% | 38.5% | 42.3% |
| Predicted unknown | 0 | 18 | 17 |
| Predicted ineligible | 0 | 0 | 0 |

The updated gate fixes the false restriction inferred from ordinary prose about
current customer challenges. Two India roles remain withheld: they require the
applicant to **currently reside in Bengaluru or Hyderabad**, not merely be able to
work somewhere in India. The locked country-level labels call these eligible because
an India route exists; the final product gate conservatively marks them unknown until
the subnational residence requirement is resolved. No candidate location was used in
this benchmark. The reported 81.8% recall is against the original broad geographic
labels; it must not be presented as proof of two final gate defects, nor silently
changed to 100% by relabeling after seeing predictions.

The initial normalizer also produced spurious city/state versus shorter city/country
conflict warnings. A separate fresh collection of the same 26 IDs had **identical
title, description and source URL strings in all 26 cases**. Raw feeds from that run
are archived under `/tmp/careerkit-eligibility-refresh-raw/raw-*.json`. The first
collection saved normalized objects only, so the refresh is not falsely described
as replay of the original raw response. Subsequent offline replay of those archived
raw feeds through the final normalizer and gate again admitted 9/11 country-level
positive cases, with exactly the same summary metrics as final frozen-snapshot scoring.
Both final runs flag the actual current-residence requirement on the two withheld
India roles. The raw replay keeps normalizer changes measurable without extra requests.

All 13 foreign-location cases are deferred as unknown rather than explicitly rejected.
That is safe for this binary shortlist policy, but it is not correct three-way
classification under the benchmark's stronger geographic label policy. Reporting
only eligible precision would conceal that uncertainty burden. Reviewers must still
resolve deferred entries; unknown is not a claim of legal ineligibility.

## Output-size proxy

For the same 26 rows, compare serialized normalized Job JSON against a compact object
containing source URL, title, location and the complete gate result. Keep **every row**
in both representations so savings do not merely reflect dropping rejected jobs.

- Full normalized posting JSON: 388,993 UTF-8 bytes.
- Compact route JSON: 9,715 UTF-8 bytes (final gate on frozen snapshots).
- Final payload reduction: 97.50% (initial gate: 10,378 bytes, 97.33%).

These are serialized byte counts, not measured model tokens, API cost, memory use,
latency, or a guarantee that the compact summary preserves enough detail for ranking.
The saved `payloads.json` contains exact string pairs for a separate tokenizer audit.
The final raw-normalization replay serialized 389,809 full bytes and the same 9,715
compact bytes (97.51% reduction); warnings/normalized fields changed despite identical
posting descriptions. Raw descriptions remain available for review and downstream fit evaluation. Evidence
strings are bounded, so a reviewer may need the original posting to resolve context.

## Reproduce

With the saved corpus, no network is needed:

```bash
uv run python tools/benchmark_eligibility.py score \
  /tmp/careerkit-eligibility-benchmark /tmp/careerkit-eligibility-results.json
```

The scorer verifies snapshot hashes and emits per-row predictions, metrics, and
`payloads.json` beside the snapshots. To obtain a **new** corpus from the labeled URLs:

```bash
uv run python tools/benchmark_eligibility.py collect /private/new-eligibility-snapshots
uv run python tools/benchmark_eligibility.py score \
  /private/new-eligibility-snapshots /private/new-eligibility-results.json
```

Fresh collection fails explicitly if a selected posting has disappeared; it never
silently replaces it with an easier example. Revisit labels before interpreting a
fresh run because live descriptions can change. New snapshots receive new hashes,
but automated collection cannot independently reconfirm the old human labels.

To replay location normalization against the subsequently archived raw feeds without
network access, use a new output directory, then score it:

```bash
uv run python tools/benchmark_eligibility.py replay \
  /tmp/careerkit-eligibility-refresh-raw /tmp/careerkit-eligibility-replayed
uv run python tools/benchmark_eligibility.py score \
  /tmp/careerkit-eligibility-replayed /tmp/careerkit-eligibility-replayed-results.json
```

Collector/replayer outputs are required to remain outside Git source checkouts.

## Limits and next checks

Only three Greenhouse employers and an India-focused route are covered. No eligible
worldwide-remote example was present in this sample; worldwide route precision is
therefore unmeasured. No Ashby/Lever/Freehire live sample or true contradictory-country
positive case was included. Definitions deliberately exclude relocation assumptions.
Labels came from one independent audit pass, not multiple blinded human raters.
This corpus can expose defects but should not become the sole target for rule tuning:
retain a separate held-out public set and fictional adversarial tests.

## Token counts and overseas coverage

On the 26 frozen postings, local tokenization using tiktoken 0.14.0 and `o200k_base` counted **77,005** tokens for the full normalized records and **2,347** for compact geographic decisions including their evidence. This is a **96.95% reduction in the serialized text for that operation**. The comparison holds the rows constant. It excludes tool schemas, prompts, output generation, context caching, browser calls and retries. A prior workflow already using summaries would see a smaller saving. To reproduce with the optional tokenizer in a benchmark environment, run `python tools/count_discovery_tokens.py SNAPSHOT_DIRECTORY/payloads.json` after scoring.

Two additional public employer checks exercised positive paths missing from the 26-row corpus. The first pass withheld both. After a parser correction, the Canonical Python Engineer posting produced the worldwide remote route and Cogent Labs AI Engineer produced the overseas sponsorship route. These are regression examples used during development, so they are reported separately from the locked benchmark. [Canonical posting](https://canonical.com/careers/5143074/python-engineer-remote) · [Cogent Labs posting](https://cogentlabs.breezy.hr/p/da9ab38c15b5-ai-engineer)

## Improvements in priority order

1. **Measure working shortlists for each role family.** The 26-posting sample includes roles outside the candidate's target. Track unique eligible jobs meeting professional requirements per 100 fetched rows across AI, FDE, software and consulting. Compare results with independent role-level labels across several ATSs and a later collection date.
2. **Resolve geographic unknowns with less manual work.** Add explicitly scoped applicant-location metadata, more country and language coverage, and a separate reason for city residency versus willingness to move. Test ambiguous international wording, conditional sponsorship and negative examples on unseen employers before broadening automatic selection.
3. **Measure browser value on the difficult subset.** Use the same unresolved requisitions with static inspection and paired, isolated OpenCode Browse. Track how often each path returns correct evidence, cost per resolved case, blocked pages and elapsed time. A successful handshake or a shorter summary alone does not establish a cheaper end-to-end workflow.

## Target-role replay and board recovery

A separate live Freehire search collected 40 rows for AI Engineer and Forward Deployed Engineer, ten per page over two pages per query, without a country filter. Only public query parameters were sent. We replayed the same normalized descriptions against the existing local reviewed profile. Candidate facts stayed on disk. The table compares requirements as saved against a reparse using additional explicit qualification headings.

| Professional screening outcome | Saved rows | After heading repair |
|---|---:|---:|
| Source excluded | 20 | 20 |
| No structured required skills | 15 | 10 |
| Required qualification lacks evidence | 5 | 9 |
| Insufficient required-skill evidence | 0 | 1 |
| Passed professional screening | 0 | 0 |

Four of the 20 permitted rows had a positive geographic route. Sixteen required further geographic review. Extracting qualifications from five additional permitted rows improved the explanation but delivered zero additional strong matches. The current highest-value source improvement is finding the employer's actual requisition for catalogue-only results and measuring how many *confirmed strong matches* that recovers. Lowering the threshold without a labeled professional-fit comparison would conceal this failure. Use `uv run python tools/benchmark_targeted_discovery.py replay SNAPSHOT.json REVIEWED_PROFILE.sqlite3` for local replay.

The full Canonical Greenhouse board exceeded the former 2 MB response-size limit. We added a title-first public index lookup, which retrieved the live Python Engineer requisition in one index read and one detail read. The network body cap is now 12 MB; index-first remains useful for larger boards and to avoid unnecessary full-board reads. Test with `uv run career jobs search --provider greenhouse --board canonical --role "Python Engineer" --index-first --limit 1`. Batch search also accepts this flag. It evaluates a bounded prefix of title matches (up to 20 details per board), so it is suitable for specific titles.
