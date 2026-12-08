# Requirement parser repair checkpoint — 2026-11-02

Baseline source: `67a9d2a` (following profile/posting freshness fixes). Baseline data:
the unchanged 25-posting live benchmark collected on 2026-11-02. No network refetch,
new candidate approval or employer submission was performed.

## Changes

- Explicit preferred/preferable/desirable/desired wording is optional even beneath a
  mandatory section heading. Whole sentences and alternatives remain intact.
- Mixed mandatory/optional statements, negated preference and parenthetical optional
  scope produce review warnings rather than invented qualification categories.
- Unheaded long prose after a qualification list no longer automatically becomes a
  skill. Recognizable employer-policy paragraphs terminate the section. Actual policy
  implementation responsibilities are retained.
- Hyphenated labels and responsibility prose remain supported. Bullet recognition
  precedes label recognition, so a short bullet containing a colon cannot terminate
  the section or acquire a duplicate bullet marker.

This repairs the reproduced F12/F13 cases, not the whole F04 extraction problem.
Ambiguous sentences remain in `description` and review warnings; the current score
cannot meaningfully quantify that uncertainty. Manual extraction review remains required.

## Regression discovery and correction

The first proposed repair (private run2) lost six genuine qualification instances
across two postings and two responsibility paragraphs. Independent comparison caught
this before commit. Hyphenated labels and responsibility continuations were restored.

A subsequent attempt (run4) exposed a precedence error: the expanded label pattern
matched short bullets containing colons, dropping following items. Independent review
again rejected it. Moving bullet handling before colon-label parsing fixed the issue;
new fictional tests cover both required and responsibility sections. Run3 is retained
as intermediate evidence, not a separate accepted benchmark.

Final candidate run5 compared every normalized field against baseline:

| Metric | Baseline run1 | Run5 |
| --- | ---: | ---: |
| Opportunities / nonempty required sections | 25 / 25 | 25 / 25 |
| Required items | 191 | 183 |
| Preferred items | 62 | 66 |
| Responsibility items | 78 | 78 |
| Generated draft packages | 25 | 25 |
| Validated draft PDFs | 50 | 50 |
| Distinct resume bodies | 1 | 1 |
| Fit score range | 0–0 | 0–0 |

Six explicit optional clauses moved from required to preferred. Two qualifications
with ambiguous parenthetical scope moved to visible review warnings. Two policy
paragraphs were removed from preferred items. All original responsibility strings
are retained. The deliberately ambiguous items must be resolved before relying on a
score; removing a clause from required does not establish candidate eligibility.

Ranking and tailoring failures remain unresolved. This checkpoint does not turn the
25 drafts into ready-to-send applications. No new visual inspection is claimed.

## Verification and recovery

Full checks: **192 tests passed, four expected failures** (F01/F02/F08/F09), Ruff lint,
format and diff whitespace checks passed. F12/F13 tests now pass normally; additional
fictional tests cover modality, boundaries, parentheses, alternatives and colon bullets.

Private intermediate/final outputs are retained beneath:
Use the snapshot directory from your private benchmark run.
Each run includes state, backup, normalized package snapshots, Markdown, watermarked
PDFs and aggregate results. Run2/run4 rejection reviews and run5 final review are
retained. Original live baseline `live-2026-11-02/run1` is never overwritten.

Read `docs/PROGRESS.md` and `docs/failure-register.md` before continuing. Next: F04
structure-aware extraction and F05 location contradictions, followed by F01/F09
reviewed evidence mappings. Always use a new private output directory: the benchmark
harness itself still needs F14/F15 repair. Preserve snapshots and before/after reviews;
do not accept higher scores or nonempty fields as proof of semantic correctness.
