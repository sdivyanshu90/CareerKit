# Audit evidence — 2026-11-09

Read the [main audit and plan](../comprehensive-audit-and-plan.md) and
[gap register](../audit-gap-register.csv). The four reports are independent read-only
reviews at source `5da7667`. No real candidate information is included.

Run from the repository root after `uv sync --locked`:

```bash
uv run python docs/audit-evidence/matching-probes.py
uv run python docs/audit-evidence/approval-race-probe.py
uv run python docs/audit-evidence/state-probes.py
uv run python docs/audit-evidence/security-probes.py
uv run python docs/audit-evidence/document-probes.py
```

These are **defect demonstrations**, not passing acceptance tests. Several deliberately
catch exceptions and print an observed bad result, so exit zero is not a repaired
product. They create fictional temporary databases/documents; no network or application
submission is required. Inspect each script before execution. Do not run with personal
CAREERKIT_HOME; the state probe sets its own temporary value internally.

The document probe's archived copy adds directory creation so it can run after /tmp
cleanup. Formatting/import cleanup preserves probe behavior. Other report-only cases
were executed inline and have input/results in the corresponding report, not a falsely
claimed standalone regression test. Existing checked-in result JSON records observations
from the audited source and may intentionally differ after repairs.

Promote each case into a meaningful isolated pytest regression as its repair begins.
Never update an expected result merely to make a defect look correct. Scripts and
reports contain original /tmp references for provenance; these archived copies avoid
depending on the continued existence of those original temporary files.
