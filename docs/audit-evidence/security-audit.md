# CareerKit security/provider/privacy deep audit

Read-only audit of current checkout, 2026-11-09. No production files changed, no real
candidate data accessed and no external requests/messages sent in this audit. Existing
network suites: **53 passed**. Additional fictional probes live in
`/tmp/careerkit-security-probes.py`; results are in
`/tmp/careerkit-audit-security-hd6l2h31/results.json`.

These findings distinguish reproducible defects from inspection limits. Passing
checks is not proof that the product is secure by default or issue-free.

## Reproduced defects

### S1 — Medium: malformed PDF annotation crashes importer

- Boundary: `src/careerkit/profile.py:_read_resume`, `read_resume`; CLI `guarded`.
- Repro: generate a valid one-page PDF with pypdf; set `/Annots` to an array containing
  `NumberObject(1)`; call `read_resume`. Result: uncaught `AttributeError:
  'NumberObject' object has no attribute 'get'`.
- Impact: a malformed/untrusted resume defeats the promised clean paste/import fallback.
  This is a parser availability defect, not evidence of code execution or data exfiltration.
- Repair: validate annotation container/entries and action object types before reading;
  normalize malformed annotation errors into privacy-safe importer errors (or skip invalid
  optional links with a warning). Avoid swallowing unrelated programmer defects globally.
- Acceptance: malformed annotation array/scalar/action, missing indirect reference and
  null entries yield a controlled result; no traceback/source bytes, no lost valid text
  silently; valid text PDFs and links remain intact.

### S2 — Medium: schema-v3 backup restore can publish unusable database

- Boundary: `src/careerkit/storage.py:restore_backup` schema validation.
- Repro: backup a normal v3 Store with one fictional job; remove `job_revisions` table
  from backup while retaining user_version=3; restore into fresh root. Restore succeeds.
  `Store(restored).job_history(id)` then raises `no such table: job_revisions`.
- Cause: required-table/column checks cover original seven tables but omit v3 table.
- Repair: validate all version-specific tables/columns/invariants before publishing;
  ensure every supported command can read the restored schema. Do not publish first
  and hope Store initialization repairs a declared-current schema.
- Acceptance: missing/wrong job_revisions table/columns rejects atomically, fresh target
  stays without a database, valid v3 history restores faithfully.

### S3 — Medium: legitimate v2 backups cannot be restored

- Boundary: `src/careerkit/storage.py:restore_backup` version whitelist.
- Repro: create faithful v2 schema (original tables plus events.details, no job_revisions,
  user_version=2). Restore errors `Unsupported backup schema` although Store supports
  v2→v3 migration. Whitelist is `(1, SCHEMA_VERSION)`, excluding historical v2.
- Repair: accept every explicitly supported migration source version and migrate a
  temporary snapshot before publishing; validate each source schema appropriately.
- Acceptance: v1/v2/v3 restore round trips; future/invalid versions reject atomically.

### S4 — Medium: fresh unchanged source retrieval appears stale indefinitely

- Boundary: `src/careerkit/storage.py:Store.save_job` dedup branch.
- Repro: save URL-backed fictional job retrieved in 2025; reimport same body with
  retrieved_at=2026-11-09. Returned/stored job retains 2025 timestamp.
- Impact: users cannot distinguish an actually stale listing from one just checked;
  no retrieval log or separate last_checked timestamp exists. This also hinders source
  freshness diagnosis despite recorded content revisions.
- Repair: record latest retrieval separately from content revision time, updating it
  even for unchanged responses without invalidating reviewed packages solely for time.
- Acceptance: unchanged re-fetch updates last_checked; content revision count stable;
  changed fetch creates revision; existing application history stays intact.

### S5 — Low: valid quoted charset fails source decoding

- Boundary: `src/careerkit/security.py:safe_fetch` content-type charset regex.
- Repro (mock DNS/transport): HTTP 200, `text/plain; charset="iso-8859-1"`, Latin-1
  bytes containing accented text. Current regex misses quoted value and assumes UTF-8,
  returning a decode failure/manual fallback.
- Repair: use standard MIME parameter parsing, including case-insensitive keys and
  quoted values, while retaining an explicit codec policy/error fallback.
- Acceptance: quoted/unquoted mixed-case parameters decode equivalently; unknown
  encodings and malformed byte sequences fail safely; body limits remain effective.

## Boundaries checked and observations

- Mocked redirect to `file:///etc/passwd` was rejected before local content access.
  Existing tests cover private/mixed DNS, pinned TLS hostname, unsafe schemes/ports,
  LinkedIn blocking, redirects and size/deadline cases; all 53 currently pass.
- Tested instruction-like posting text receives both untrusted-data and suspicious-
  instructions warnings. No Python evaluation, shell execution or credential access
  exists in the provider code. Warnings are heuristic; arbitrary prompt injection is
  still a model-side trust boundary and these tests cannot establish immunity.
- Code inspection confirms explicit network operations are confined to public job GET
  fetches. No profile POST/telemetry path was found. Source URL requests may still expose
  the user's chosen query/path to that source, as expected for explicit imports.
- HTML report data is escaped and external assets are absent; CSP restricts scripts to
  the bundled hash. This audit did not execute an adversarial browser suite.
- Runtime storage checks reject symlink ancestors, database sidecars/hardlinks and
  ordinary Git checkout roots; files/directories use private POSIX modes. Local-user
  concurrent path mutation remains outside a hardened boundary and is documented.
- Resume/JSON/backup source reads reject symlink leaf files but do not reject symlink
  ancestors. They are explicitly chosen local input paths, so this is not independently
  proof of arbitrary unauthorized reads; documentation should avoid broader claims.
- Profile CLI output deliberately contains private content. Parser warning suppression
  helps avoid source-byte logs; terminal/transcript capture by Codex or shell remains
  outside the CLI's retention control. Backups and exports contain historical private
  data, are unencrypted, and require user-chosen destinations.

## Inspection limits and plan items (not proven exploits)

- DNS lookup and HTTP status/header reception have no end-to-end deadline. Body deadline
  starts after `getresponse`; inactivity timeouts do not equal a total request budget.
  Investigate bounded resolver/header execution with slow-trickle tests. Body time checks
  may overrun by one socket timeout. Existing docs acknowledge this limitation.
- Robots checks have per-request sleeps but no cross-process source scheduler or cache.
  Repeated invocations refetch robots immediately; a durable source-policy cache and
  last-request timestamps would support rate compliance across processes. 429 currently
  fails without retry; this is safe but not an automatic recovery strategy.
- Providers do not expose configured-source health/freshness storage or source access
  policy records. Generic robots compliance alone does not establish terms permission;
  documented user entitlement remains necessary.
- Parsing untrusted PDFs/OOXML happens in-process. File/page/expanded-size caps are useful
  but not CPU/memory isolation. No adversarial decompression/time-budget proof performed.
- Backup validation trusts package/review/evaluation JSON more than profiles/jobs. Since
  docs require trusted backups, do not claim hostile-database restore is fully hardened.
- POSIX testing cannot establish Windows ACL enforcement or filesystem publish semantics.
- Any browser profiles, Codex sessions, diagnostic logs and `/tmp` experiment artifacts
  used by the implementation/audit are **operational artifacts**, not product tracking
  state. They must have separate retention/cleanup rules; `career delete` cannot promise
  their deletion. Do not move real resume artifacts into source fixtures or Git history.

## Suggested order

Fix S1–S3 before claiming clean resume/backup recovery; add freshness semantics for S4;
fix MIME parsing S5; then isolate resource-budget, rate scheduling and browser/privacy
checks as explicit hardening work with measurable acceptance, not blanket assurances.
