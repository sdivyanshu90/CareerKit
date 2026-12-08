# Real-document import benchmark

Date: 2026-11-02. Baseline: implementation at d4911ba. The candidate authorized a
local benchmark using a supplied PDF. Neither the PDF, extracted text, contact details,
nor professional claims are included in this repository. Detailed artifacts were saved
in a private temporary directory outside the checkout; temporary artifacts may expire.

## Measured results

| Check | Result |
|---|---|
| PDF pages | 1 |
| Extracted characters | 4,192 |
| Parsed facts | 49 |
| Fact categories | 29 experience, 12 project, 5 skill, 1 education, 1 contact, 1 other |
| Median extraction + parsing time, 10 runs | 39.8 ms on the implementation environment |
| CLI import and profile retrieval in a new process | Passed |
| Facts automatically approved | 0, as required |
| PDF URI annotations | 10 |
| Annotation targets absent from extracted text | 10 |
| Draft creation with unapproved facts | Correctly rejected |

Ranking against the repository's fictional demonstration posting returned zero and
no strong matches because the candidate facts were unapproved and preferences unset.
This checks the evidence gate; it is **not an assessment of the candidate's job fit**.
No candidate facts or application package were approved on the candidate's behalf.

## Observed quality gaps

- Physical wrapped lines become independent facts, splitting achievements and skills.
  The count of 49 is therefore not a count of complete professional claims.
- Some PDF text runs concatenate words, punctuation and numbers. A comparison with
  pypdf layout extraction repaired one checked spacing defect. This is preliminary
  evidence, not proof that layout mode preserves every document's reading order.
- The open-source engineering heading is not recognized; its content remains in the
  preceding experience category, and the heading itself becomes a fact.
- URI annotation targets are not imported. Visible link labels do not preserve their
  destinations, so portfolio and evidence references are incomplete.
- Employment and project headings are not linked structurally to their following
  achievements. Selecting facts independently can lose employer/project context.

## Assessment and next implementation work

The import is operational and appropriately conservative about approval, but the
unassisted structured output is not ready for application generation. Passing the
fictional test suite did not establish real-document extraction quality.

Priorities: preserve safe PDF URI annotations with provenance; compare extraction
modes on varied fictional PDFs; join wrapped bullets without merging separate entries;
recognize common section variants; preserve parent employment/project context. Add
fictional regression fixtures reproducing these structures, not copies of candidate
content. Then rerun this benchmark before requesting candidate review of the profile.

Scope: text extraction, profile parsing, persistence, and unapproved ranking/drafting
gates. No visual PDF comparison, real-job matching, approved application generation,
or submission was performed. Timing excludes CLI process startup and is not a general
performance guarantee.

## Follow-up fixes verified on 2026-11-02

The revised importer retains all 10 URI annotation targets (including passive telephone
links), produces 39 provisional facts, and links 12 achievements to employer/project
context. Geometric PDF spacing repairs the checked concatenation defect without dropping
non-whitespace text. All facts remain unapproved. Fictional regression cases exercise
wrapped bullets, section variants, link filtering and context approval invalidation.
These results supersede the initial baseline above; arbitrary resume layouts still need review.
