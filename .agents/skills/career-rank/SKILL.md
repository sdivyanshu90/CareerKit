---
name: career-rank
description: Rank CareerKit opportunities and explain one job's fit, eligibility constraints and evidence gaps.
---

# Evaluate job fit

Start a shortlist with `uv run career jobs rank --summary --top 10`. This keeps full assessments in private storage and returns a small table of results as JSON. For a selected opportunity use `uv run career jobs rank JOB_ID` to inspect its evidence and full explanation. Use `--weights FILE` for a user-specified seven-dimension rubric.

Show the evidence for consequential requirements, partial or missing matches, hard conflicts and the recommended action. Explain any uncertainty about location, sponsorship, pay, tenure and responsibilities before shortlisting. Scores measure the saved rubric. Keep semantic observations separate from its arithmetic.

Correct extracted posting details with `career jobs show JOB_ID` and `career jobs update JOB_ID PRIVATE_JSON`. Correct candidate evidence through the profile workflow and reconfirm changed facts. Rank again after corrections.
