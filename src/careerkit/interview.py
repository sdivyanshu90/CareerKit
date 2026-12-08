"""Grounded preparation scaffold for a Codex conversation."""

from careerkit.models import Job, Profile


def prepare(profile: Profile, job: Job) -> str:
    stories = [
        f
        for f in profile.effective_approved_facts()
        if f.category in {"experience", "achievement", "project"}
    ]
    lines = [
        f"# Interview preparation: {job.title}",
        "\n## Source notes",
        f"Posting source: {job.source_url or 'User-provided description'}; retrieved {job.retrieved_at}.",
        "Employer identity and claims in the posting are not independently verified. No company research has been fetched.",
        "\n## Likely topics (hypotheses)",
        *[f"- Explain an example involving {r}." for r in job.required + job.responsibilities],
        "- Discuss technical tradeoffs, collaboration, conflict, and learning from failure.",
        "\n## STAR story outlines (candidate-approved evidence)",
    ]
    for fact in stories:
        lines.extend(
            [
                f"\nEvidence {fact.id}: {fact.text}",
                "- Situation: ask candidate for context.",
                "- Task: clarify personal responsibility.",
                "- Action: ask what the candidate actually did.",
                "- Result: use only supplied outcomes; do not invent metrics.",
            ]
        )
    lines.extend(
        [
            "\n## Research record (source versus hypothesis)",
            "Record every company claim as either a SOURCE FACT with its dated citation or a"
            " HYPOTHESIS; never merge the two. Regenerating preparation creates a new version"
            " and preserves notes.md, so keep ongoing research entries there.",
            "",
            "| Topic | Type | Detail (fact with dated source) or hypothesis | Next action |",
            "| --- | --- | --- | --- |",
            "| Example product shipped 2025 (fictional format) | SOURCE FACT | company changelog, updated date | verify locally |",
            "| - | HYPOTHESIS | Team likely uses Python | ask in interview |",
            "",
            "\n## Questions for the interviewer",
            "- What would success look like in the first three months?",
            "- Which technical and organizational challenges matter most?",
            "- How does the team give feedback and support development?",
            "\n## Mock interview",
            "In Codex, ask one question at a time, wait for the answer, then give evidence-grounded feedback. Start: Tell me about a relevant project and your personal contribution.",
            "\n## Checklist",
            "- [ ] Verify company facts using dated sources and label hypotheses separately.",
            "- [ ] Practice a technical explanation relevant to the role.",
            "- [ ] Complete STAR details without adding unsupported claims.",
            "- [ ] Confirm interview format, time zone, accommodations and logistics.",
            "- [ ] Prepare questions and review the submitted application version.",
        ]
    )
    return "\n".join(lines) + "\n"
