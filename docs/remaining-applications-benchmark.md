# Historical 24-posting application benchmark

A replay of 24 previously fetched job postings used a private structured profile to test ranking, document generation and restart behavior. Public results contain aggregate engineering measurements. The private inputs and generated materials stay with the operator.

## Results

| Check | Result |
| --- | --- |
| Packages drafted / hard failures | 24 / 0 |
| Nonzero fit scores | **0 / 24** |
| Partial-match rows / gap rows | 219 / 322 |
| Required, preferred, responsibility rows | 178 / 66 / 78 |
| Packages selecting all 27 facts | **24 / 24** |
| Distinct resume bodies | **1 / 24** |
| Distinct cover-letter evidence bodies | **1 / 24** |
| Deterministic review passed | 24 / 24 |
| Unapproved export blocked | 24 / 24 |
| Reproducible score / persisted package | 24 / 24 |
| Valid PDFs (2-page resumes, 1-page letters) | 48 / 48 |
| Explicit seniority extracted | **0 / 24** |
| Work arrangement extracted | **0 / 24** |

All packages passed the deterministic grounding checks. The review also found weak role discrimination, repetitive resume content, missing location constraints and gaps in requirements extraction. A successful PDF or a nonzero score alone could not establish suitability.

## Reproduction

Run the snapshot benchmark against authorized private inputs using a fresh data directory. See [live benchmark methodology](live-job-benchmark.md) and the [failure register](failure-register.md). The current comparison is in [live validation](live-validation-current.md).
