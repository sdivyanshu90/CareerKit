# Profile construction and correction

The CLI conservatively keeps resume lines, not a semantic reconstruction of chronology. Check the first-line name, section assignment, split entries and dates after import. Scanned PDFs require manual text or external OCR; do not claim OCR was performed.

For edits, `career profile export <new-private-path.json>`, edit that JSON, then `career profile load <path>`. Loading resets approval for new/changed facts; do not edit the database or insert approval flags. Keep stable fact IDs for corrections. Read `src/careerkit/models.py` when detailed schema information is needed.

A fresh conversational profile can be loaded from this minimal shape (replace fictional/example values with what the user actually supplied):

```json
{
  "schema_version": 1,
  "name": "Candidate name",
  "locale": "en",
  "paper_size": "A4",
  "facts": [
    {"id": "experience_1", "category": "experience", "text": "Exact user-supplied experience", "source": "unverified", "source_ref": "onboarding interview", "approved": false}
  ],
  "preferences": {"roles": [], "remote": "any"}
}
```

Collect contact details, roles/employers/dates, achievements with actual outcomes, skills, education/certifications and project/portfolio links. Each substantive statement becomes a fact. Allowed categories are contact, experience, achievement, skill, education, certification, project, link and other. Sources are user-confirmed, resume-derived, externally-sourced and unverified; source origin is separate from the candidate's approval flag. Externally sourced facts need a source reference and candidate review. Tags must describe supported skills, not aspirational keywords.

Ask about desired roles/seniority, locations, work arrangement, relocation, salary/currency/period if supplied, industries, goals and dealbreakers. Preferences support roles/locations/industries/goals/dealbreakers lists; seniority; remote (any/remote/hybrid/onsite); relocation; salary_min; currency; salary_period (year/month/hour); and hard_remote/hard_location/hard_salary booleans. Explain that free-text dealbreakers currently use literal phrase matching and relocation/goals need semantic review. Do not infer visa status or local hiring conventions. Paper size is A4 or LETTER.

Show resulting facts and preferences, invite corrections, load the corrected JSON and approve only confirmed fact IDs with `career profile approve <id> ...`. `--all --yes` must never shortcut the user's review. Finish by naming unresolved evidence and the next useful evaluation step.
