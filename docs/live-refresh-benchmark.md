# Fresh live benchmark — 2026-11-02, 16:52 UTC

Code checkpoint: `6333827`. Re-fetched employer listings and individual postings
between 16:52:02 and 16:52:12 UTC through CareerKit's safe public GET connector.
**25 distinct live opportunities across six employers**, with zero retrieval errors.
These are the same 25 URLs as the earlier sample; all descriptions were unchanged.
This is a fresh availability check and rerun, not 25 newly discovered opportunities.
The public URLs are listed in [the original source index](live-job-benchmark.md#public-source-index).

Used the same isolated, previously approved benchmark-only professional facts from
the actual supplied resume. No fictional postings were used. Original source data,
contact details and candidate-specific results remain outside the repository.

| Check | Measured result |
| --- | --- |
| Live retrieval / nonempty required fields | 25/25 each |
| Draft packages / deterministic grounding | 25/25 each |
| Valid watermarked draft PDFs | 50/50; resumes 2 pages, letters 1 page |
| Reproducible scores, deduplication, reopened state | 25/25 each |
| Unapproved export rejection | 25/25 (harness F15 caveat still applies) |
| Backup/restore | All 25 opportunities restored |
| Separate CLI calls: rank each, list, report, doctor | 28/28 successful exits |
| Score range | **0–0: still not useful for ranking** |
| Distinct resume / cover-letter evidence bodies | **1 / 1: tailoring still fails** |
| New package approvals or benchmark submissions | **0** |

These results describe the historical build and its public-posting benchmark. Missing or incomplete location and seniority fields reduced ranking reliability. Repeated document content across different roles exposed a tailoring defect.

The [failure register](failure-register.md) records the repairs, reproduction steps and remaining limits. The [current live validation](live-validation-current.md) reports the later measurement. Store individual decisions, applicant answers, receipt evidence and recovery files in the local private data directory.
