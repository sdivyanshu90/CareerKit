# Architecture decision record · MVP

Status: implemented, 2026-11-01. Independent community project.

## Decisions

1. **Codex is the reasoning interface.** Native skills call an ordinary Python CLI.
   No model SDK, separate API credential, agent server or runtime compatibility layer.
   Explicit searches, URL imports and approved portal actions use the network. Codex may
   process user-provided information remotely according to the user's Codex settings.
2. **Validated facts instead of one prose profile.** Pydantic schema v1 contains
   contact, experience, achievement, skill, education, certification, project and link
   facts, provenance, approval, and structured preferences. Each fact has a stable ID.
   Resume extraction preserves non-whitespace PDF content while repairing geometric spacing, joins indented bullet continuations and records safe link targets. Optional parent_id references retain employer/project context. Codex and the candidate organize
   complex chronology and missing fields by editing private JSON. New/changed facts
   lose approval. Preferences do not count as professional evidence.
3. **SQLite is authoritative.** Profile revisions, jobs, status events, evaluations,
   application versions and reviews share a private database. PDF/Markdown files are
   derived artifacts. Transactions and foreign keys protect consistency; migration 1
   creates a fresh database atomically; migration 2 adds event detail snapshots for
   interview-stage, follow-up and outcome history. Migration 3 adds immutable posting
   revisions and backfills existing jobs. Migration 4 adds the typed submission-receipt
   ledger. Migration 5 adds watched boards and posting snapshots. Changed reimports retain the opportunity ID,
   update current fields and append a revision/event. Unchanged URL aliases do not create
   revisions. `career jobs history` exposes prior snapshots. Future schema versions are rejected. Restore
   accepts validated v1-v5 backups, migrates a staging copy, revalidates it and publishes
   atomically. Further migrations must be additive and tested against fixtures; automatic
   downgrade is absent.
4. **Inspectable matching.** Seven weighted dimensions total 100 by default. Exact
   case-insensitive phrase/tag matches get credit; partial lexical matches are shown
   without credit. Unknown dimensions earn zero rather than inflating the score by
   dropping their weight. Hard conflicts force final score to zero; no conflict does
   not assert eligibility. Inputs, weights, algorithm version and hash are saved, so
   evaluations can be recomputed without a model. Goals and equivalence need Codex review.
5. **Grounding before prose freedom.** v0.1 reorders/selects approved facts in extractive
   drafts. Every claim maps to a fact ID. Cover letters use a modest fixed introduction,
   selected evidence, and closing; they are intentionally conservative. For improved
   wording, edit the profile fact with the candidate, reconfirm, and draft a new version.
   Arbitrary model-written document replacement is not accepted. This limits writing
   quality but avoids claiming an automated entailment check can prove free prose.
6. **Separate review and human approval.** Draft → deterministic review → Codex/editorial
   review → revision if needed → explicit candidate approval → PDF export. Native
   reviewer delegation is optional; the CLI never assumes a subagent API. The approval
   binds the exact package hash. Current profile changes (including preferences and unselected evidence) block export;
   revision numbers and import diagnostics alone do not invalidate approval.
   Editing the posting retains old draft snapshots; regenerate to target changed requirements.
7. **Portable documents.** ReportLab plus pypdf avoids TeX and browser installs. A small
   packaged ATS template uses single-column text, bundled dependency fonts and A4/Letter.
   Complete extracted-text equality, page limit and baseline geometry are checked before
   publication. Unicode fonts can be supplied explicitly; unsupported glyphs fail loudly.
8. **Public connector boundary.** `JobProvider` supplies normalized `Job` objects;
   Greenhouse public employer-board GET endpoints are the initial connector. Generic
   HTTPS imports require robots permission and bounded fetches. Provider content never
   receives execution privileges. No LinkedIn scraping or application POST endpoint.
   Hidden, aria-hidden, inline display/visibility-hidden and common visually-hidden
   HTML is removed before extraction; a posting containing only hidden content fails
   closed. Hidden URLs are not followed.
9. **Evidence is separate from testimony.** A typed receipt records a confirmation URL,
   confirmation-email text, application ID or screenshot the candidate supplies. URLs
   must be public HTTPS without credentials; screenshot bytes are hashed but never
   stored in SQLite. Duplicate `(job_id,sha256)` evidence is rejected. The first receipt
   moves a pre-application job to applied and reports label it `receipt`; a blanket
   status without evidence stays `self-reported`. Receipts are not independently
   verified, never trigger a fetch or submission, and do not claim an employer outcome.
10. **Resumable application targets.** A campaign uses a private search checkpoint
    for selections, source snapshots, linked searches and the active step. The CLI
    reconciles attempted jobs and receipts from SQLite after each restart. The batch
    lock serializes queue changes and the reservation check. It is released before
    interactive submission review. The SQLite reservation survives a crash and blocks
    a second attempt. Campaign totals credit unique new board receipts. The database
    backup alone cannot reconstruct the active queue or private portal files.
11. **One reviewed portal submission.** A separate candidate decision authorizes
    the exact package, export manifest, captured form, permitted destinations,
    field values and confirmation rule. The optional Chromium adapter rechecks the
    populated form around a distinct interactive confirmation. The browser can
    transmit fields during filling. An ambiguous outcome requires reconciliation
    and stays outside the confirmed count. [Operating instructions](operating-rules.md)

## Repository map

```
.agents/skills/       six Codex-native workflows and focused references
src/careerkit/
  models.py          profile/fact/preference/job/status contracts
  profile.py         text extraction, correction and approval
  storage.py         SQLite transactions, versions, backups and private files
  security.py        pinned HTTPS, URL policy and content sanitization
  jobs.py            normalization, connector protocol, Greenhouse, filters/dedup
  matching.py        reproducible score and evidence explanations
  applications.py    drafts, review, approval and export
  batches.py         provider snapshots, deduplication and shortlist recovery
  campaign.py        application stages, replacement queue and receipt totals
  portal.py          plan validation, attempt reservations and outcome events
  portal_mapping.py  editable suggestions for approved contacts and resume PDF
  portal_browser.py  guarded capture, form checks and interactive execution
  portal_cli.py      single-job portal commands and confirmation prompts
  receipts.py        receipt validation, canonicalization and SHA-256 evidence hashing
  documents.py       renderer protocol, ATS rendering and validation
  templates/         packaged document layout settings
  reports.py         escaped offline HTML snapshot
  interview.py       grounded prep scaffold
  cli.py             user-facing commands
```

## Data and privacy boundaries

`platformdirs.user_data_path('careerkit')` determines private storage; override with
`CAREERKIT_HOME` outside the source checkout. POSIX directory/file modes are 0700/0600;
Windows relies on account directory ACLs. A runtime `.gitignore` excludes all local
files even if a user tracks their home directory. This does not protect against
`git add -f`, malicious local software or explicit copies.

SQLite tables: `profiles(revision,data,created)`, `jobs(id,fingerprint,data)`,
`applications(job_id,status,applied_at,follow_up,interview_stage,outcome)`,
`events(job_id,at,status,note,details)`, `evaluations(job_id,data,created)` (legacy raw evaluations and G04 assessment-contract
envelopes both live here; envelopes carry `contract_sha256`, `profile_sha256`,
`job_sha256` and `weights_sha256` and are kept by
`applications assessment save/verify`),
`packages(job_id,version,data,created)`, `reviews(job_id,version,data,created)`,
`job_revisions(job_id,version,data,at,reason)` and
`submission_receipts(id,job_id,package_version,channel,kind,value,sha256,observed_at,note,created)`.
Dates are UTC ISO strings; follow-ups are calendar dates in the user's workflow.

The database backup contains profiles and all package text, not only tracking.
Receipt metadata includes a screenshot label or an exact excerpt from a portal transcript,
along with the original file’s digest. Keep the source evidence files separately.
Exported PDF/Markdown packages live under
`applications/<id>/v<N>/export-<id>/`; evidence and
review JSON accompany them. Database backups are sufficient to regenerate documents
with the same installed template and fonts, but not byte-identical historical PDFs.
Archive those files separately when exact binary preservation is required.
