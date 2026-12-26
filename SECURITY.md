# Security and privacy

CareerKit is local-first, not an encrypted vault. Do not commit personal data.
Please report security issues privately to the repository maintainers using the
hosting platform's private vulnerability reporting when enabled. No messaging
feature or general account connector exists. Portal automation never reads existing
browser credential or cookie stores. See [quiet campaigns](docs/quiet-campaigns.md)
for the optional candidate-installed submission scope.

## Threat model

Untrusted inputs include job pages, live employer forms, redirects, form labels,
confirmation text, descriptions, resumes, JSON imports, document containers and
saved external backups. Trusted components are the local OS, Python
dependencies, this installation, candidate approvals, and the user's active Codex
session. A hostile process running as the same user is outside the protection boundary.

- HTTPS only, standard port, no credentials, no proxy inheritance, TLS hostname
  verification, DNS resolved once and pinned to a public address. Mixed public/private
  DNS, loopback, link-local, private, reserved and tunneling addresses are rejected.
  Every redirect is revalidated. LinkedIn hosts are blocked, including redirects.
- Fetches use socket timeouts, bounded redirects, a 12 MB body cap, body deadline and
  no compressed responses. No cookies, login automation, retry loops or CAPTCHA bypass.
  Generic HTML checks robots.txt and fails closed if unavailable. Greenhouse uses
  documented public GET APIs. A robots allowance is not a license or terms agreement:
  use only sources you are entitled to access. On denial/failure, paste permitted text.
- Optional portal automation is separate from robots-aware public fetching. It
  requires a dedicated profile under CareerKit private storage and fills forms in
  a new incognito context. Exact HTTPS URL/origin allowlists, public-address
  validation, Chromium host-resolver pinning at launch, disabled proxy inheritance,
  redirect/subresource revalidation and bounded timeouts limit navigation. Every
  additional origin needs an explicit candidate `origin_note`. Runtime secrets and
  OTPs use hidden input in memory; plans, events and errors exclude them. Existing
  browser credential/cookie stores are not read, and CAPTCHA/anti-bot controls are
  never bypassed. Browser/OS crash artifacts remain outside the protection boundary.
- Portal plans bind the exact approved package, verified export files, form
  descriptor and redacted review. Unmapped or changed fields stop the attempt.
  In interactive mode, populated values, upload filenames, destination and attestations require a
  distinct final confirmation. One reserved attempt is used; `acknowledgement_observed`
  is not `applied`. A clicked button, HTTP 200 or disappeared form is not delivery;
  only candidate-supplied employer confirmation can support a receipt/applied status.
- A standing permit authorizes disclosure of the selected facts, PDF and contact
  fields to matching boards without interactive review. It trusts the candidate's
  choice of employer, URL, roles and locations. A permit is private local data.
  Protect it and the account that can install it. The CLI binds it to a profile
  digest, rechecks it at dispatch and counts even interrupted reservations against
  the cap. A malicious local process could replace it or modify the tracker.
  The restricted browser disables page scripts, blocks redirects and extra
  requests, requires one native form and skips extra questions. No code can
  verify the employer's honesty or prevent it from retaining submitted data.
- HTML scripts/styles are discarded; terminal and bidirectional controls stripped from
  fetched text. Suspicious instruction phrases produce warnings. Detection is heuristic,
  not a proof of safety. Skills explicitly treat all source content as data; embedded
  commands must never be executed. Python does not execute imported code or templates.
- PDF/DOCX/TXT/Markdown imports require explicit local regular files under size limits;
  symlink input paths are rejected. DOCX expanded sizes and PDF page counts are capped.
  Scans and encrypted PDFs fail with a manual-text fallback. No OCR or remote conversion.
  Parser libraries are not sandboxes; hostile decompression/complex PDFs can still consume
  resources. Use OS isolation for documents from unknown senders. Parent-directory races
  or concurrent local filesystem mutation are not a hardened multiuser boundary.
- SQLite uses parameterized SQL and private file permissions. Outputs are atomic private
  files, and managed storage rejects symlink ancestors and the source checkout. The
  report escapes all data, includes a restrictive CSP, and loads no external assets.
- Imported facts and changed facts remain unapproved. Approval is an explicit candidate
  attestation, not independent verification of truth. Deterministic checks reject changes
  to generated claim text. A model cannot silently approve on the user's behalf under
  the skill workflow. CLI `--yes` is an explicit human/operator attestation for automation;
  it must not be used by an agent absent actual candidate confirmation.
- No telemetry or hidden uploads. Explicit job requests send URL/board parameters, not
  the profile. Codex may send information you ask it to read to its model service:
  local-first storage does not imply local model inference. Review your Codex policies.

## Operational limits

Private files and backups are not encrypted. Use device encryption and account access
controls. Windows permission enforcement depends on user ACLs; POSIX tests cannot prove
Windows ACL behavior. Exports to paths you explicitly choose may enter synced folders.
Doctor performs no external request. OS DNS timing and HTTP header parsing rely on the
platform; body deadlines are checked between bounded socket reads. Rate-limited sources
fail without retries. There is no global cross-process request scheduler.

`career backup` saves all database history; `career restore` accepts a local trusted
backup into an empty storage directory. Do not restore databases from strangers.
`career delete --confirm DELETE` deletes managed runtime data, not external exports,
backups, Codex conversation history or secure disk remnants. Inspect the storage path
with `career init` first. This is deletion, not guaranteed forensic erasure.

PDF validation detects missing/altered extracted text, excess pages and off-page
baselines; it cannot establish aesthetic quality or every clipping/overlap case.
Inspect PDFs visually before use. Never mistake a fit score for eligibility or hiring
advice; work authorization and legal requirements need human verification.

Portal coverage uses fictional unit tests and intercepted fictional Chromium pages,
not real employer delivery. Incognito form contexts are intended to keep entered
secrets and site cookies out of the dedicated persistent profile; this is not
forensic erasure or a guarantee against OS/browser crash artifacts. Use a fresh
dedicated profile, never a personal one, protect it as sensitive data and delete it
when no longer needed. A count alone grants no permission to submit.
