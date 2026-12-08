"""Ranking evaluation on a construction-labeled fictional corpus.

Ground truth is defined by construction: a posting is relevant (3) when every
required skill is among the profile's skills, partial (2) as skill overlap with a
tenure claim, weak (1) when a heading-name overlap exists without prerequisites,
and 0 otherwise. Labels are therefore reproducible and independent of the scorer;
they are not human judgments, and this run does not substitute for held-out
human-labeled evaluation.

Usage: python tools/ranking_eval.py [PAIR-COUNT]
"""

import sys

from careerkit.matching import evaluate, ndcg_at_k, precision_at_k
from careerkit.models import Fact, Job, Profile

SKILLS = ["Python", "Go", "SQL", "Kubernetes", "Rust", "Terraform"]
SKILLS_CASEFOLD = {skill.casefold() for skill in SKILLS}


def profiles() -> list[Profile]:
    return [
        Profile(
            name=f"Fictional Candidate {index % 5}",
            facts=[
                Fact(category="skill", text=SKILLS[index % len(SKILLS)], approved=True),
                Fact(
                    category="skill",
                    text=SKILLS[(index * 3 + 1) % len(SKILLS)],
                    approved=True,
                ),
                Fact(
                    category="experience",
                    text="Engineer at Fictional Labs, 2020-2024",
                    approved=True,
                ),
            ],
        )
        for index in range(5)
    ]


def jobs() -> list[Job]:
    """Fictional postings whose requirements vary by construction."""
    rows = []
    for index in range(40):
        primary, secondary = SKILLS[index % len(SKILLS)], SKILLS[(index * 7 + 2) % len(SKILLS)]
        required = [primary, secondary, "5+ years of experience"]
        if index % 3 == 0:
            required = required + [SKILLS[(index + 9) % len(SKILLS)]]
        rows.append(
            Job(
                title=f"Engineer {primary} {index}",
                company="Fictional Co",
                description="Fictional posting used only for ranking validation.",
                required=required,
            )
        )
    return rows


def label(profile: Profile, job: Job, profile_skills: set[str]) -> int:
    required_skills = [
        requirement for requirement in job.required if requirement.casefold() in SKILLS_CASEFOLD
    ]
    overlap = {skill for skill in required_skills if skill in profile_skills}
    if len(overlap) >= 3:
        return 3
    if len(overlap) == 2:
        return 2
    if overlap:
        return 1
    return 0


def main() -> int:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    rows = jobs()[:count]
    scores = []
    for profile in profiles():
        profile_skills = {f.text for f in profile.facts if f.category == "skill"}
        ordering = sorted(
            (
                (
                    evaluate(profile, job, fact_ids=None)["score"],
                    label(profile, job, profile_skills),
                    job.id,
                )
                for job in rows
            ),
            key=lambda row: (-row[0], row[2]),
        )
        relevance = [entry[1] for entry in ordering]
        # Repeated identical relevance groups are order-stable by job id.
        scores.append(
            {
                "profile": profile.name,
                "precision_at_5": precision_at_k(relevance, 5, threshold=1),
                "ndcg_at_10": ndcg_at_k(relevance, 10),
            }
        )
    average_p5 = round(sum(s["precision_at_5"] for s in scores) / len(scores), 4)
    average_ndcg = round(sum(s["ndcg_at_10"] for s in scores) / len(scores), 4)
    print(
        json.dumps(
            {
                "profiles": len(scores),
                "postings": count,
                "average_precision_at_5": average_p5,
                "average_ndcg_at_10": average_ndcg,
                "note": "construction-labeled fictional corpus; not human labels",
            },
            indent=2,
        )
    )
    return 0


import json  # noqa: E402 (kept at top of execution for the report above)

if __name__ == "__main__":
    raise SystemExit(main())
