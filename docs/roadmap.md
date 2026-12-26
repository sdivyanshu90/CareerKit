# Prioritized roadmap

Current priority is defined by the [2026-11-09 audit and phased repair plan](comprehensive-audit-and-plan.md)
and [gap register](audit-gap-register.csv). The older shipped/next lists below are
historical scope descriptions, not proof of passing product-quality acceptance.

## Next release priorities

1. Improve skill matching on the live 26-posting corpus. Six postings still need requirements structured by hand. Collect candidate-reviewed relevance judgments and test false positives alongside misses.
2. Improve role-specific cover letter prose through candidate-approved paraphrases and independent editorial review. Re-run the blinded comparison before making a comparative quality claim.
3. Complete real employer-portal and international-document acceptance for the approval-bound portal adapter. Preserve exact package/form hashes, server-issued verification limits, identity-question review and a distinct populated-form confirmation; never turn it into an unattended batch loop.

## Shipped MVP

- Six native Codex skills and deterministic Python CLI.
- Structured profiles, conservative PDF/DOCX/Markdown/paste import, correction and approval.
- Public Greenhouse discovery, safe URL/manual imports, normalization, dedup and filters.
- Reproducible weighted matching, hard constraints, evidence and uncertainty snapshots.
- Extractive resume/letter drafts, traceable claims, separate review, versions and approval.
- ATS PDF and editable Markdown, text/page/layout checks, paper/font configuration.
- SQLite tracking/events, offline searchable report, interview preparation scaffold.
- Typed submission-receipt ledger with hash dedupe, receipt-backed vs self-reported labels,
  validated v1-v4 backup restore and hidden-content posting guard.
- Approval-bound portal capture/plan/attempt ledger and DNS-pinned incognito Chromium
  adapter with fictional unit/browser coverage; real employer delivery remains unvalidated.
- Private exports, database backup/restore/deletion and local diagnostics.

## Immediate repair priority

The [path to 9.5](path-to-9.5.md), [audit plan](comprehensive-audit-and-plan.md) and
[gap register](audit-gap-register.csv) define current priority. The 2026-11-09
campaign shipped: consent/recovery (N01/N06/N17/N19/N20 + G16 receipts), matching
truth (N02-N05/N07/N08, N21/N22, G06), the saved assessment contract (G04/G05,
digest-bound), provenance (N09-N12, G01/G02 partial), PDF hardening
(N13/N14/N16/N18), typed findings (G08), employer hierarchy (F07), the reviewed
mapping library and the claim paraphrase ledger (G04/G07 remainders), artifact
manifests (F16 partial) and the research-record template (F18). Remaining blockers:
second lawful provider + rate scheduling (G11/G12), full artifact archive restore
(F16 remainder), reimport/freshness UX (G03/G10), attestation boundary (G09),
parser isolation (G20), shaping/script coverage (G24), and the Phase E evidence
gates (F19/F20/labels). Run the full suite and Ruff after
each repair; do not treat removed expected-failure markers as product evidence.

## Next: reliability and quality

1. Run recorded human acceptance in Codex CLI and IDE on all supported OSes; inspect
   representative international resumes and PDFs, including long names and complex scripts.
2. Improve structured employment extraction and chronology without silently approving facts.
   Keep extractive/manual fallback; add field-level source spans and merged profile imports.
3. Add candidate-approved paraphrase mappings with explicit semantic review, then richer
   letters and resumes. Do not replace the current exact grounding gate with opaque scoring.
4. Expand semantic requirement mappings as reviewed evidence; retain deterministic scoring.
   Add responsibility/seniority rubrics, localized aliases and eligibility data contracts.
5. Improve discovery requirement extraction, source refresh history, rate scheduling and
   provider diagnostics. Add another documented public ATS connector behind JobProvider.
6. Improve editable document templates, separate resume/letter page limits, complex-script
   shaping and visual regression checks; support exact binary archives in backups.
7. Add structured company-research provenance and deeper interview practice records.

## Future only (not implemented)

Codex plugin packaging; more regional sources; opt-in Gmail/calendar integrations;
optional local semantic search; advanced career
analytics; optional OpenCode support; template marketplace; advanced interview simulation.
No runtime compatibility layer or integration credentials are required by this MVP.
