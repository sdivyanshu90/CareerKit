# CareerKit state/profile/CLI deep audit

Read-only production audit on 2026-11-09. Repro script:
`/tmp/careerkit-deep-state-probes.py`; run using `.venv/bin/python` from checkout.
All probe data is fictional and stored under a private `/tmp/careerkit-deep-state-*`
directory. No production files edited and no real candidate output inspected.

## Proven defects

### P1: Approval inheritance is inconsistent across workflows

Files/functions: `cli.py:profile_revoke`, `profile.py:approve`,
`matching.py:evaluate`, `interview.py:prepare`.

Repro: create parent employment fact and child achievement; approve both; revoke
parent. The child remains `approved=true`. `evaluate()` still credits its Python
requirement and `prepare()` still labels its text candidate-approved evidence.
The draft path correctly rejects the unapproved parent, and `load_correction`
invalidates descendants, so callers disagree about the meaning of approved evidence.

Repair: one shared effective-approval predicate that checks every ancestor, used by
matching, interview and drafts; revoke should invalidate descendants explicitly.
Approval should either require parent confirmation or visibly report a child pending
its parent instead of an apparently approved usable fact.
Acceptance: approve parent/child then revoke parent through CLI; no descendant match,
interview story or draft claim survives; independent unrelated evidence still works.

### P2: Supported schema-v2 backups cannot be restored

File/function: `storage.py:restore_backup`.

Repro: build valid v2 database (events.details present; no job_revisions), back up,
restore. It fails `Unsupported backup schema` because the accepted tuple is
`(1, SCHEMA_VERSION)` and SCHEMA_VERSION is 3. Store itself migrates v2 successfully.

Repair: accept every supported migration starting point and validate its exact schema
before copying/migration. Acceptance: v1, v2, v3 backups all restore/migrate to current
without losing history; future versions fail without publishing a destination.

### P2: Restore accepts invalid current-schema backup and publishes broken state

File/function: `storage.py:restore_backup`.

Repro: create a schema-v3 backup, drop job_revisions while retaining user_version=3.
Restore succeeds. `Store(restored).job_history(id)` then raises
`OperationalError: no such table: job_revisions`. Current schema validation never
requires the new table; current-version Store skips its creation.

Repair: version-specific table/column validation must include job_revisions. Validate
history IDs/versions and JSON as well as current jobs/profiles; packages, reviews and
evaluation JSON are currently unchecked too. Migrate/validate the staged copy before
publishing. Acceptance: missing/malformed history table, invalid JSON/history IDs and
unsupported schema leave no published database; valid old backups still migrate.

### P2: Evidence source line references do not locate original source text

File/function: `profile.py:parse_resume`.

Repro input: name at line 1, blank line 2, Experience at line 3, blank line 4,
employer at line 5, bullet at line 6 and continuation at line 7. Stored source refs
are `line 3` for employer and `line 4` for merged bullet. Empty lines were discarded
before numbering. Merged facts retain only a single start reference rather than span.
PDF references also name line numbers in transient extraction rather than a persisted
page/span coordinate, and the original/extracted source is not archived by CLI import.

Repair: enumerate original lines before filtering; record merged source spans; retain
private source text/hash and extraction metadata so provenance is reproducible.
Acceptance: every recorded text span resolves against the saved source revision,
including blank lines, wrapped paragraphs, repeated imports and multiple PDF pages.

### P2: DOCX hyperlink destinations are silently lost

File/function: `profile.py:_read_resume` DOCX branch.

Repro: create DOCX paragraph containing a hyperlink labeled Portfolio whose URI is
`https://example.invalid/portfolio`. `read_resume` retains Portfolio but omits URI.
PDF annotation URIs now have explicit handling; equivalent DOCX relationships do not.

Repair: inspect safe hyperlink relationship targets in body/tables (and supported
headers/footers), preserve provenance, deduplicate without fetching them.
Acceptance: fictional DOCX links survive import; unsafe scheme targets excluded;
ordinary paragraphs/tables retain order and document input is never executed.

### P2: Malformed weights JSON escapes friendly CLI handling

Files/functions: `cli.py:job_rank`, `matching.py:evaluate`, `cli.py:guarded`.

Repro: `weights.json` containing JSON number `5`; run jobs rank ID --weights file.
CliRunner exit=1, exception=TypeError, output empty. The real process exposes traceback
rather than an actionable configuration error. `dict(weights)` precedes type validation.

Repair: validate object type and seven numeric fields before conversion/calculation;
return an actionable error without raw profile/posting content.
Acceptance: null, number, string, list, nested values, missing keys, bool, infinity/NaN
and all-zero weights fail cleanly; valid object remains reproducible.

## Additional correctness/usability observations

- `delete_data` only accepts current SCHEMA_VERSION. A valid untouched v1/v2 state is
  refused until another command happens to migrate it. Deletion should identify a
  known managed database without needing to mutate it first (or explain the recovery).
- Applied timestamps record the first time the operator marks applied, not necessarily
  the user's historical submission date. No `--applied-date` correction option exists.
  The unrestricted manual status interface itself is appropriate: it records user
  testimony and does not claim to verify a remote submission. Keep that distinction.
- Status history now snapshots interview stage/follow-up/outcome in details, but returns
  details as a JSON-encoded string within JSON. Decode consistently for clients.
- Re-importing a resume replaces the active profile and loses prior approvals in the
  active revision. Old revisions persist in SQLite, but no public history/restore
  profile command exists. Provide safe revision inspection/rollback and merge preview.
- `publish_new` requires same-filesystem hardlink support; e.g. unsupported removable
  filesystems fail backup. This is a documented portability restriction, not an
  overwrite/data-loss bug. A safe alternative publication strategy deserves tests.

## Requirement gaps / limits, distinct from proven bugs

- Work history remains text Facts with parent_id; employer, title, start/end dates,
  achievement links and education fields are not dedicated structured records.
  Parent context improves safe selection but doesn't provide chronology validation,
  experience duration, overlapping-role analysis or independent field corrections.
- Evidence stores source type, source_ref string, approval and timestamp. It lacks an
  immutable source object/hash, extraction method/version, page/character span and
  separate candidate attestation identity. Import-derived source claims are therefore
  not fully reproducible provenance even though application snapshots preserve text.
- Preferences are stored structurally, but locale is not used to localize presentation;
  roles/seniority/location/salary periods don't establish legal eligibility.
- Interview CLI is explicitly a scaffold. It neither fetches company facts nor stores
  researched claims/sources, mock answers, feedback or prep progress. The Codex skill
  can do conversational research; do not advertise automatic company research in CLI.
  Topic generation is generic templating; STAR entries need human context.
- Offline report's minimum counts/stages/search table is implemented and data is HTML
  escaped with restrictive CSP. It doesn't show notes, interview stage, outcomes or
  an actionable overdue-follow-up queue; these are UX improvements, not failure of
  the minimal report requirement. Snapshot freshness requires regeneration by design.
- Doctor tests SQLite and document rendering locally, but configured sources don't
  exist as stored configuration. It prints a generic provider description rather than
  validating a user's source settings or live access. Distinguish readiness from reachability.

## Recommended sequence

1. Unify effective evidence approval across every consumer and test revocation.
2. Repair versioned backup validation/migration coverage before adding new schema.
3. Preserve source spans and DOCX links; add profile history/recovery commands.
4. Introduce structured employment/source models with additive migration, not loose
   parser-only metadata. Keep candidate correction/reapproval semantics explicit.
5. Improve CLI validation and practical tracking dates; then enhance interview/report UX.
