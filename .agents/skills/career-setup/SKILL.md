---
name: career-setup
description: Build or correct a CareerKit candidate profile from a resume, pasted details, or a conversational onboarding interview.
---

# Candidate onboarding

Use `uv run career` from the CareerKit checkout (or `career` when installed). Check repository README and `career --help` for installation and command details. Keep private artifacts in the storage directory printed by `career init`, never in the source checkout.

Run `career init`. Offer the appropriate path: `career profile import <resume.pdf|resume.docx|resume.md>`, `career profile paste` with user-supplied text on stdin, or an interview. Inspect existing `career profile show` before replacing a profile.

Read [profile workflow](references/profile.md) for corrections, interview construction and preferences. Extracted lines are provisional; show the candidate facts with IDs, source, category and approval state. Ask targeted follow-ups instead of guessing dates, employers, degrees or outcomes. Explain that profile text shared in Codex enters the existing Codex session even though CareerKit storage is local.

After the candidate confirms specific facts, run `career profile approve <ids>`; `--all` is appropriate only after they reviewed all facts. Use `--yes` only to record actual confirmation already received. Finish with profile revision, unresolved details and a useful next step: import a posting and evaluate it.
