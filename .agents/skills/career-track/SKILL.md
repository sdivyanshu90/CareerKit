---
name: career-track
description: Update CareerKit application statuses, interview stages, notes and follow-ups, or generate an offline application dashboard.
---

# Track the search

Use `uv run career` from the CareerKit checkout (or `career` when installed). Check repository README and `career --help` for installation and command details. Keep private artifacts in the storage directory printed by `career init`, never in the source checkout.

Use `career applications list` (optionally `--status <status>`) and `career applications history <id>` to identify the opportunity. Apply a user-reported update with `career applications status <id> <status>`, optionally `--note`, `--follow-up YYYY-MM-DD`, `--interview-stage`, or `--outcome`.

Valid statuses: discovered, shortlisted, drafting, ready, applied, interviewing, offer, rejected, withdrawn, archived. Applied means the candidate actually submitted; generating documents does not establish submission. Preserve history rather than editing SQLite directly.

Run `career report` for a local read-only HTML snapshot and show its path. For explicit exports use `career applications export-data <new-private-path.json>`; `career backup <new-private-path.sqlite3>` includes profiles, drafts, reviews and history. Export destinations contain private data. Consult CLI help before restore or deletion; deletion needs explicit user intent and does not remove external copies. Follow-up dates are tracking data, not permission to send messages or connect a service.
