# Discovery method benchmark

On this small public-posting sample, **title matching with the explicit senior-title exclusion has the highest early-career target F1 (0.222)**. It still retrieves only one of three relevant roles. Project-keyword matching adds one experienced platform role and no early-career target. These results do not establish a universally best search method or validate candidate fit.

## Independent labels and sources

Collected public Greenhouse boards on 2026-12-08: [Turing](https://boards-api.greenhouse.io/v1/boards/turing/jobs?content=true) (31 postings), [Sauce Labs](https://boards-api.greenhouse.io/v1/boards/saucelabs/jobs?content=true) (12), and [Commvault](https://boards-api.greenhouse.io/v1/boards/commvault/jobs?content=true) (56). The benchmark selects 34 of those 99, including 26 previously labeled geography cases and eight additional engineering/adjacent cases. Canonical's feed exceeded the bounded fetch size in the preceding collection and is excluded, not treated as an empty board. No candidate information was used.

[Locked labels](../tools/benchmarks/method-labels.json) contain public URLs, source IDs, reasons and snapshot hashes. Labels were assigned from full descriptions **before running or reading the discovery rules**. The target is hands-on AI, backend/data-platform or forward-deployed engineering, with an advertised experience range overlapping 0–3 years and without explicit senior/staff/principal/leadership scope. QA, enterprise IT administration, marketing/frontend, sales and commercial partnerships are excluded. This is a narrower research target than a user's full software, consulting and implementation search remit; out-of-target is not an unsuitable-job judgment.

There are 18 family-relevant roles, seven early-career-compatible roles across all families, and three satisfying both. The three positives are [Field Engineer, AI Labs](https://job-boards.greenhouse.io/turing/jobs/5985543004) (1–5 years), [Data Engineer](https://job-boards.greenhouse.io/saucelabs/jobs/8402713) (3+ years, the boundary), and [Software Engineer – Backend](https://job-boards.greenhouse.io/commvault/jobs/5349251008) (accepts internships/academic/personal projects). Only Data Engineer is independently labeled India-accessible. This policy deliberately does not mean “zero experience required.”

## Methods and early-career results

`signals(job)` provides title and project-description regex matches. Union means either; intersection requires both. The early-career variants exclude titles containing senior, sr, staff, principal, manager, director or lead through `senior_title`. That exclusion does **not** validate experience requirements hidden in a description. Default project terms were used; no extra user phrases were added.

| Method | Selected | True positives | False positives | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Title | 8 | 1 | 7 | 12.5% | 33.3% | 0.182 |
| Title + senior-title exclusion | 6 | 1 | 5 | 16.7% | 33.3% | 0.222 |
| Project | 1 | 0 | 1 | 0% | 0% | 0 |
| Union | 9 | 1 | 8 | 11.1% | 33.3% | 0.167 |
| Intersection | 0 | 0 | 0 | undefined | 0% | 0 |
| Union + senior-title exclusion | 7 | 1 | 6 | 14.3% | 33.3% | 0.200 |

The title-plus-exclusion ablation isolates the project channel's contribution: adding project terms contributes one false positive for the early-career target and no true positives. Intersection returns nothing; undefined precision is not perfect precision. Every method misses the Field Engineer and Data Engineer positives because neither matches the default title/project expressions. Generic Software Engineer requires 5+ years and three FDE descriptions require 8+ years, illustrating why title exclusions cannot establish early-career suitability.

For **family relevance regardless of experience**, union performs best: precision 88.9%, recall 44.4%, F1 0.593 (8/18 positives retrieved). Title yields 87.5% precision, 38.9% recall, F1 0.538. Project is 100% precise on its single family match but recalls only 5.6%. The added [Platform Engineer – Enterprise AI](https://job-boards.greenhouse.io/turing/jobs/6234874004) is relevant to the family but requires 6+ years. Thus family relevance and early-career usefulness lead to different conclusions.

## Geography and employer source yield

Adding the conservative India route gate to each method retrieves **zero of the one India-plus-target positive**. Title and union retain two non-target roles; their early-career variants retain one. Project and intersection retain none. All have zero target recall/F1. The gate correctly recognizes the Data Engineer location, but retrieval misses it first; geography filtering cannot recover an upstream miss.

Geography labels describe country-level routes, whereas `india_route` can return unknown for foreign roles without affirmative sponsorship or for an explicit current-city requirement. Unknown is withheld rather than asserted ineligible. These are binary shortlist metrics, not three-way geographic-status agreement or verified work authorization. See [the separate eligibility benchmark](eligibility-benchmark.md).

Employer yield below is measured **within the labeled subset**, independently of channel precision. “Selected / true positives” refers to the early-career target before geography.

| Source | Feed rows / labeled rows | Target positives | Title | Project | Union | Intersection | Title + exclusion | Union + exclusion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Turing | 31 / 13 | 1 | 3 / 0 | 1 / 0 | 4 / 0 | 0 / 0 | 3 / 0 | 4 / 0 |
| Sauce Labs | 12 / 8 | 1 | 3 / 0 | 0 / 0 | 3 / 0 | 0 / 0 | 1 / 0 | 1 / 0 |
| Commvault | 56 / 13 | 1 | 2 / 1 | 0 / 0 | 2 / 1 | 0 / 0 | 2 / 1 | 2 / 1 |

This tests local selection over public ATS feeds, not web-search engine discovery, social sources, employer coverage, response rates or monitoring latency.

## Reproduction and evidence

[The benchmark tool](../tools/benchmark_methods.py) verifies every saved normalized snapshot hash, runs the deployed methods, and computes TP/FP/FN, precision, recall and F1. [Committed aggregate results](../tools/benchmarks/method-results.json) retain all tables, per-source metrics and source-module hashes. Runtime full descriptions remain outside the repository. The original snapshot directory for this run is `/tmp/careerkit-method-benchmark`; full row-level results are `/tmp/careerkit-method-results.json`.

```bash
uv run python tools/benchmark_methods.py /tmp/careerkit-method-benchmark /tmp/method-results.json
# Explicit network recollection, to a new private directory:
uv run python tools/benchmark_eligibility.py collect /tmp/method-fresh --labels tools/benchmarks/method-labels.json
uv run python tools/benchmark_methods.py /tmp/method-fresh /tmp/method-fresh-results.json
```

Recollection uses current public feeds and recalculates snapshot hashes; **review changed descriptions and labels before treating it as a replication**. A removed posting fails collection explicitly. `/tmp` snapshots are ephemeral, so preserve them outside the repository for exact offline replay; committed labels and aggregates alone cannot reconstruct full descriptions. The geography corpus mixes original normalized snapshots with later extra cases, and can retain conservative normalization conflicts; this does not affect title/project matching.

This is a convenience sample from three employers with only three target positives, one annotator and no inter-rater check, heavily weighted toward experienced roles. It is not a random market sample, a held-out large evaluation, or evidence that all software/consulting opportunities are covered. No confidence claim is warranted. Future improvements should expand independently labeled early-career examples and employer diversity, identify experience requirements from descriptions, cover field/data/platform title variants, and evaluate changes on a fresh held-out corpus rather than tuning to these labels.

Validation executed: offline benchmark on all 34 hash-verified snapshots; Ruff formatting and lint checks on the benchmark tool. Public-feed fetching was exercised during collection, not mocked for this measurement. Normal automated tests should continue to mock network services.
