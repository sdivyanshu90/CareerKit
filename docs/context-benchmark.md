# Contextual discovery: independent employer holdout

The new combined `context_match(job)` improves over title matching on this small sample, but it is **not a dependable early-career eligibility filter**. Its initial held-out precision and recall are both 25%. Its stronger 75% F1 on the original 34 postings is a development result, not independent validation.

## Protocol

On 2026-12-08, collected 47 public postings from [Sarvam's Ashby feed](https://api.ashbyhq.com/posting-api/job-board/sarvam) and 30 from [LiveKit's Ashby feed](https://api.ashbyhq.com/posting-api/job-board/livekit). Selected ten roles from each, covering relevant, adjacent and explicitly experienced positions. These employers and the Ashby provider differ from the preceding three-employer Greenhouse corpus. Lever boards named `sarvam` and `atlan` returned HTTP 404; they were not treated as successful sources. Collection uses the product's bounded safe fetch and sends no candidate data.

[Twenty independent labels](../tools/benchmarks/context-holdout-labels.json) were frozen from descriptions before reading or importing `context_match`. The implementation was fixed before scoring. Labels retain public posting URLs, rationales and normalized snapshot hashes. Four postings affirmatively overlap the 0–3-year experience boundary; thirteen are out of scope or explicitly more experienced. Three family-relevant roles have no numeric experience range or early-career invitation: **unknown**, excluded from primary target metrics and reported separately. Missing experience is not proof of junior suitability.

The narrow family remains hands-on AI, backend/data-platform and customer deployment engineering. Frontend, security, commercial enablement, marketing and non-coding presales are out of this benchmark's scope, even when reasonable opportunities under a broader user search. A role requiring three years qualifies at the boundary; this does not establish suitability for someone with zero years. Geography and personal qualifications are not part of these metrics. All four confirmed positives are India-based Sarvam roles; LiveKit's sampled remote roles are region-restricted, not worldwide.

## First frozen-rule results

| Dataset | Method | Scored | TP | FP | FN | Precision | Recall | F1 | Unknown selected |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| New employer holdout | Title + senior-title exclusion | 17 | 0 | 2 | 4 | 0% | 0% | 0 | 2 / 3 |
| New employer holdout | Context | 17 | 1 | 3 | 3 | 25% | 25% | 0.250 | 2 / 3 |
| Original development set | Title + senior-title exclusion | 34 | 1 | 5 | 2 | 16.7% | 33.3% | 0.222 | 0 |
| Original development set | Context | 34 | 3 | 2 | 0 | 60% | 100% | 0.750 | 0 |

The combined method wins observed F1 in both sets. The difference in held-out recall is **one posting**, so it is weak evidence rather than a robust performance claim. Treating selected unknowns as failures would reduce context precision to 1/6 (16.7%); treating them as successes would raise it to 3/6 (50%). Neither assumption is justified by the postings.

The held-out context true positive is Strategic Deployment Engineer (3–6 years). False negatives are Data Scientist, Evaluations (3–6), Embedded Data Scientist (2–5), and Machine Learning Operations Engineer (3–5). False positives include Embedded Infrastructure Engineer (4–8 years), Forward Deployed Engineer (7+ years), and Software Development Engineer 2, Frontend (outside the narrow family). The first two show that the initial experience exclusion misses ordinary range and “years of experience” constructions. Source-only stack mentions do not establish a role's primary function.

On the development set, context recovers all three target roles but retains Platform Engineer requiring 6+ years and a QA automation role outside the narrow family. This explains why an apparent development recall improvement must not be equated with verified early-career suitability.

## Source yield and artifacts

Of ten Sarvam holdout postings, context selects four: one true positive, two false positives and one unknown. Title selects two: one false positive and one unknown. Of ten LiveKit postings, each method selects two: one false positive and one unknown. There are no confirmed early-career positives at LiveKit in this sample. Employer source yield is separate from matching quality; this does not compare overall board availability or web-search coverage.

Committed aggregate results preserve module hashes:

- [Holdout results](../tools/benchmarks/context-holdout-results.json)
- [Development results](../tools/benchmarks/context-development-results.json)
- [Scoring and recollection tool](../tools/benchmark_context.py)

```bash
uv run python tools/benchmark_context.py score /tmp/careerkit-context-holdout /tmp/context-holdout-results.json
uv run python tools/benchmark_context.py score /tmp/careerkit-method-benchmark /tmp/context-development-results.json
# Explicit public-network recollection to a new directory:
uv run python tools/benchmark_context.py collect tools/benchmarks/context-holdout-labels.json /tmp/context-new
uv run python tools/benchmark_context.py score /tmp/context-new /tmp/context-new-results.json
```

Exact normalized snapshots and full row results remain outside the repository in the `/tmp` paths above. Preserve these privately for exact replay; temporary directories are not durable archives. Recollection can encounter changed or removed postings and cannot reproduce historical descriptions from aggregate results. Re-review labels for changed descriptions before interpreting a fresh run. Snapshot modification makes offline scoring fail hash validation. A later implementation change can be scored using these same labels, but **after inspecting these findings this corpus becomes development data**; retain the initial result and obtain another independent holdout before claiming generalization.

Validation executed: 20 held-out and 34 development snapshots scored; aggregate metric accounting and snapshot-tamper rejection checked; benchmark scripts pass Ruff lint/format. This is one annotator's convenience sample from two AI-oriented employers, four positive labels, no inter-rater validation, no random sampling, and no candidate suitability evaluation. Broader hiring conventions and software/consulting roles are not covered. The highest-value next work is robust requirement parsing with explicit uncertainty, wider role vocabulary, and new independently labeled employers after fixes.
