---
name: career-track
description: Check campaign progress, record employer receipts, update CareerKit application statuses, interview stages, notes and follow-ups, or generate an offline dashboard.
---

# Track the search

Use `uv run career` from the CareerKit checkout (or `career` when installed). Check repository README and `career --help` for installation and command details. Keep private artifacts in the storage directory printed by `career init`, never in the source checkout.

Use `career batch status RUN_ID` for campaign counts or omit RUN_ID for the latest quiet campaign. Quiet campaigns emit their completion line on recording the final qualifying receipt or on continuation. Keep interim progress private unless the candidate asks. Report confirmed board applications separately from pending attempts and parked jobs. For a request to continue applying, follow [career-apply](../career-apply/SKILL.md). Check a specific job via `career applications list` and `career applications history JOB_ID`.

Only record `applied` from candidate-supplied employer confirmation. Follow [receipt instructions](../../../docs/operating-rules.md) using `career applications receipt add JOB_ID` with the actual channel and evidence. Recording a first receipt updates an open application automatically. A portal acknowledgement, click or historic self-reported status alone earns no campaign credit.

For other updates run `career applications status JOB_ID STATUS`, optionally with `--note`, `--follow-up YYYY-MM-DD`, `--interview-stage`, or `--outcome`. Preserve history through the CLI.

Run `career report` for a local read-only HTML snapshot and show its path. For explicit exports use `career applications export-data <new-private-path.json>`; `career backup <new-private-path.sqlite3>` includes profiles, drafts, reviews and history. Export destinations contain private data. Consult CLI help before restore or deletion; deletion needs explicit user intent and does not remove external copies. Follow-up dates are tracking data, not permission to send messages or connect a service.
