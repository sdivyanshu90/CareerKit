# Acceptance audit — 2026-11-02

The original requirements were reviewed against implementation and exercised workflows.
All tests use fictional data; the authorized real-resume import is reported only in
sanitized aggregate metrics. This audit cannot prove software is free of all defects.

| Requirement area | Verification and result |
|---|---|
| Reference research and Codex support | Pinned source analysis retained; existing upstream Codex skills explicitly recognized |
| Native skills | Six manifests/reference checks; actual Codex discovery plus explicit career-apply loading and approval-gate interpretation |
| Onboarding | PDF/DOCX/Markdown/paste/JSON correction tests; resume-derived approvals remain false; conversational schema documented |
| Real resume | All 10 embedded targets retained; 39 facts, 12 parent-context links; no candidate approval inferred |
| Discovery | Public Greenhouse connector; mocked normalization, HTML lists, source aliases, filters and malformed API responses; prior live public smoke passed |
| Matching | Reproducibility, unknown data, constraints, finite weights and negative-evidence regressions |
| Applications | Context inclusion, grounded claims, current-profile/current-job review, immutable versions and atomic package publication |
| Documents | Complete extracted text, page limits, unsupported glyphs/layout errors; fictional resume and letter rasterized and visually inspected |
| Tracking | All statuses, notes, dates, interview stages, outcomes; restart persistence and schema-v1-to-v2 migration; prior stage snapshots preserved |
| Privacy/security | SSRF/DNS/redirect limits, malicious content, path/link guards, concurrent DB initialization, atomic backup/restore and deletion tests |
| Dashboard | HTML escaping/CSP tests; browser acceptance result recorded in PROGRESS.md |
| Interview | Grounded scaffold and CLI generation tested; live conversational coaching remains a Codex interaction |
| Packaging/docs | Locked sync, wheel/sdist builds, README commands, MIT notice, CI matrix and progress records |

Fixes prompted by this audit include missing PDF links, fragmented bullet facts,
context-free selection, stale approval after posting edits, negative qualification
matches, partial exports, malformed HTML requirements, source alias deduplication,
unsafe restore targets, hardlinked database files, concurrent journal races, and
loss of prior interview-stage values.

Remaining scope limits: macOS/Windows CI and IDE interaction have not been executed in
this Linux environment. Complex-script shaping, arbitrary resume layouts and nuanced
semantic fit require human review. Cover letters remain conservative extractive drafts;
company research and mock conversation are skill-guided. No external submission or
messaging is implemented. Phase 3 remains roadmap-only as requested.
