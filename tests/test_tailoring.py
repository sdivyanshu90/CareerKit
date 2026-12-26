"""Fictional employer-specific draft selections."""

from careerkit.applications import draft, review
from careerkit.models import Fact, Job, Profile
from careerkit.tailoring import select_facts


def fact(key, category, text, parent=None, approved=True):
    return Fact(id=key, category=category, text=text, parent_id=parent, approved=approved)


def role(required):
    return Job(title="Fictional engineer", description="Fictional role", required=required)


def test_job_specific_drafts_keep_parent_context_and_profile_chronology():
    profile = Profile(
        name="Fictional Candidate",
        facts=[
            fact("latest", "experience", "Example Systems, 2024–2026"),
            fact("queues", "achievement", "Built Python queues.", "latest"),
            fact("queues_copy", "achievement", "Built Python queues.", "latest"),
            fact("stats", "achievement", "Analyzed SQL queries.", "latest"),
            fact("earlier", "experience", "Example Labs, 2021–2023"),
            fact("metrics", "achievement", "Built Python metrics tools in Docker.", "earlier"),
            fact("project", "project", "Fictional Index | Python"),
            fact("result", "achievement", "Reduced lookup latency by 20%.", "project"),
            fact("skills", "skill", "Languages: Python, Rust"),
            fact("db", "skill", "Storage: SQL"),
            fact("degree", "education", "BSc, Example University"),
            fact("school", "education", "Honours in computing", "degree"),
            fact("cert", "certification", "Fictional Docker credential"),
        ],
    )
    job = role(["Python", "Docker"])
    ids = select_facts(profile, job)
    assert ids == [
        "latest",
        "queues",
        "earlier",
        "metrics",
        "project",
        "result",
        "skills",
        "degree",
        "school",
        "cert",
    ]
    assert select_facts(profile, role(["SQL"])) == ["latest", "stats", "db", "degree", "school"]
    package = draft(profile, job, ids)
    assert review(package, profile, job)["passed"]
    assert "SQL" not in package["resume"]
    assert package["resume"].index("Example Systems") < package["resume"].index("Example Labs")
    assert package["resume"].index("Fictional Index") < package["resume"].index("Reduced lookup")
    assert [claim["fact_id"] for claim in package["claims"]] == ids


def test_contacts_are_minimal_and_unrelated_private_details_stay_out():
    profile = Profile(
        facts=[
            fact("mixed", "contact", "alex@example.invalid | +1 202 555 0123 | 21 Fiction Lane"),
            fact("pair", "contact", "alex@example.invalid | +1 202 555 0123"),
            fact("annotated", "link", "mailto:alex@example.invalid"),
            fact("email", "contact", "alex@example.invalid"),
            fact("phone", "contact", "+1 202 555 0123"),
            fact("private", "other", "Fictional salary 100000. Python"),
            fact("private_url", "link", "https://github.com/fictional?token=private"),
            fact("gh", "link", "https://github.com/fictional"),
            fact("gh2", "link", "https://github.com/other"),
            fact("li", "link", "https://www.linkedin.com/in/fictional/"),
            fact("skill", "skill", "Python"),
        ],
    )
    job = role(["Python"])
    assert select_facts(profile, job) == ["email", "phone", "gh", "li", "skill"]
    profile.facts[4].approved = False
    assert select_facts(profile, job) == ["pair", "gh", "li", "skill"]
    profile.facts[1].approved = False
    assert select_facts(profile, job) == ["email", "gh", "li", "skill"]


def test_effective_approval_and_private_parents_cannot_be_bypassed():
    profile = Profile(
        facts=[
            fact("job", "experience", "Fictional Company", approved=False),
            fact("leaf", "achievement", "Built Python service", "job"),
            fact("heading", "contact", "Private address"),
            fact("nested", "project", "Python project", "heading"),
            fact("unapproved", "skill", "Python", approved=False),
        ]
    )
    assert select_facts(profile, role(["Python"])) == []


def test_role_with_unstructured_description_and_long_profile_is_bounded():
    profile = Profile(
        facts=[
            fact("unused", "skill", "Java"),
            fact("target", "skill", "Python"),
            *[fact(f"tool{i}", "project", f"Built Python package {i}.") for i in range(25)],
        ]
    )
    job = Job(title="Developer", description="We write Python services.")
    ids = select_facts(profile, job)
    assert ids == ["target", "tool0", "tool1", "tool2", "tool3", "tool4", "tool5"]
    assert select_facts(profile, job) == ids


def test_project_heavy_profile_keeps_a_work_history_entry():
    profile = Profile(
        facts=[
            fact("employer", "experience", "Fictional employer, 2022–2024"),
            fact("result", "achievement", "Reduced the build time.", "employer"),
            *[fact(f"tool{i}", "project", f"Built Python package {i}.") for i in range(25)],
        ]
    )
    ids = select_facts(profile, role(["Python"]))
    assert ids == ["employer", "result", "tool0", "tool1", "tool2", "tool3", "tool4"]
