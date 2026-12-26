"""F02/F03 tailoring regressions; all evidence is fictional."""

from careerkit.applications import draft, review
from careerkit.models import Fact, Job, Profile


def tailoring_profile():
    return Profile(
        name="Fictional Candidate",
        facts=[
            Fact(id="contact", category="contact", text="fictional@example.invalid", approved=True),
            Fact(id="python", category="experience", text="Built Python services.", approved=True),
            Fact(id="sql", category="experience", text="Designed SQL databases.", approved=True),
            Fact(id="java", category="experience", text="Built Java services.", approved=True),
            Fact(id="cooking", category="experience", text="Baked fictional bread.", approved=True),
        ],
    )


def test_emphasis_selection_is_role_specific_and_documents_render_completely():
    profile = tailoring_profile()
    python = draft(profile, Job(title="Python", description="Example", required=["Python"]))
    sql = draft(profile, Job(title="SQL", description="Example", required=["SQL"]))
    # Evidence-complete rendering: every approved fact appears in both documents.
    for fact in ("contact", "python", "sql", "java", "cooking"):
        assert fact in python["selected_fact_ids"]
        assert fact in sql["selected_fact_ids"]
    # The most relevant standalone experience appears first in its section.
    assert python["resume"].index("Built Python") < python["resume"].index("Designed SQL")
    assert sql["resume"].index("Designed SQL") < sql["resume"].index("Built Python")
    assert {claim["fact_id"] for claim in python["claims"]} == set(python["selected_fact_ids"])
    # The role drives the emphasis list.
    assert "python" in python["emphasis_fact_ids"]
    assert "sql" not in python["emphasis_fact_ids"]
    assert set(python["emphasis_fact_ids"]) != set(sql["emphasis_fact_ids"])
    # Reasons explain the emphasis and excluded facts are recorded.
    reasons = {entry["fact_id"]: entry for entry in python["selection_reasons"]}
    assert "Python" in reasons["python"]["reason"]
    assert "sql" in python["excluded_fact_ids"]
    excluded = {entry["fact_id"]: entry for entry in python["excluded_reasons"]}
    assert "no strong or partial support" in excluded["sql"]["reason"]
    assert review(python, profile)["passed"]


def test_letter_emphasis_is_bounded_and_resume_renders_every_fact():
    facts = [
        Fact(id=f"p{i}", category="skill", text=f"Built Python tool {i}.", approved=True)
        for i in range(12)
    ]
    profile = Profile(name="Fictional Candidate", facts=facts)
    package = draft(profile, Job(title="Engineer", description="Example", required=["Python"]))
    assert len(package["emphasis_fact_ids"]) <= 8
    assert len(package["excluded_fact_ids"]) >= 4
    assert len(package["selected_fact_ids"]) == 12
    assert review(package, profile)["passed"]


def context_profile():
    return Profile(
        name="Fictional Candidate",
        facts=[
            Fact(
                id="labs",
                category="experience",
                text="Engineer at Fictional Labs, 2020–2024",
                approved=True,
            ),
            Fact(
                id="python-api",
                category="achievement",
                text="Built Python APIs.",
                approved=True,
                parent_id="labs",
            ),
            Fact(
                id="python-api-copy",
                category="achievement",
                text="Built Python APIs.",
                approved=True,
                parent_id="labs",
            ),
            Fact(
                id="sql-db",
                category="achievement",
                text="Designed SQL databases.",
                approved=True,
                parent_id="labs",
            ),
            Fact(
                id="other",
                category="experience",
                text="Engineer at Other Labs, 2024–2025",
                approved=True,
            ),
            Fact(
                id="java-api",
                category="achievement",
                text="Built Java services.",
                approved=True,
                parent_id="other",
            ),
        ],
    )


def test_default_selection_preserves_parent_chronology_and_qualifiers():
    profile = context_profile()
    package = draft(profile, Job(title="Engineer", description="Example", required=["Python"]))
    assert "python-api" in package["emphasis_fact_ids"]
    assert "labs" in package["selected_fact_ids"]
    assert "java-api" not in package["emphasis_fact_ids"]
    assert "other" not in package["emphasis_fact_ids"]
    assert all(
        fact_id in package["selected_fact_ids"]
        for fact_id in ("labs", "python-api", "java-api", "other")
    )
    # Parent heading precedes its achievement in the resume and the exact
    # approved wording (including its dates) is retained.
    assert package["resume"].index("Engineer at Fictional Labs") < package["resume"].index(
        "Built Python APIs."
    )
    assert "Engineer at Fictional Labs, 2020–2024" in package["resume"]
    reasons = {entry["fact_id"]: entry for entry in package["selection_reasons"]}
    assert "Parent employment/project context" in reasons["labs"]["reason"]
    assert review(package, profile)["passed"]


def test_explicit_override_still_selects_and_adds_parent_context():
    profile = context_profile()
    package = draft(
        profile, Job(title="Engineer", description="Example", required=["Python"]), ["sql-db"]
    )
    assert set(package["emphasis_fact_ids"]) == {"sql-db"}
    assert "Designed SQL databases." in package["resume"]
    assert set(package["selected_fact_ids"]) == {"sql-db", "labs"}
    for document in (package["resume"], package["cover_letter"]):
        assert "Built Java services." not in document
        assert "Built Python APIs." not in document
    assert review(package, profile)["passed"]


def test_cover_letter_excludes_bare_context_and_limits_repetition():
    profile = context_profile()
    package = draft(profile, Job(title="Engineer", description="Example", required=["Python"]))
    letter = package["cover_letter"]
    bullet_lines = [line.strip() for line in letter.splitlines() if line.strip().startswith("- ")]
    # No bullet is the bare employer heading on its own.
    assert "- Engineer at Fictional Labs, 2020–2024" not in bullet_lines
    # The heading is used once, as context for the achievement.
    assert letter.count("Engineer at Fictional Labs, 2020–2024") == 1
    # The identical achievement text is claimed only once in the letter.
    assert letter.count("Built Python APIs.") == 1
    assert "Built Python APIs." in bullet_lines[0]
    # Role-irrelevant evidence is not used as letter evidence.
    assert "Built Java services." not in letter
    assert "Designed SQL databases." not in letter


def test_cover_letter_excludes_supported_parent_heading_as_standalone_claim():
    profile = Profile(
        name="Fictional Candidate",
        facts=[
            Fact(
                id="gateway",
                category="project",
                text="Fictional Gateway | Python, Docker",
                approved=True,
            ),
            Fact(
                id="gateway-api",
                category="achievement",
                text="Built fictional APIs.",
                approved=True,
                parent_id="gateway",
            ),
        ],
    )
    package = draft(
        profile,
        Job(title="Engineer", description="Example", required=["Docker"]),
        ["gateway-api"],
    )
    bullet_lines = [
        line.strip()
        for line in package["cover_letter"].splitlines()
        if line.strip().startswith("- ")
    ]
    assert bullet_lines == ["- Fictional Gateway | Python, Docker — Built fictional APIs."]


def test_cover_letter_uses_role_relevant_evidence_for_each_role():
    profile = tailoring_profile()
    python = draft(profile, Job(title="Python", description="Example", required=["Python"]))
    sql = draft(profile, Job(title="SQL", description="Example", required=["SQL"]))
    assert "Built Python services." in python["cover_letter"]
    assert "Designed SQL databases." not in python["cover_letter"]
    assert "Designed SQL databases." in sql["cover_letter"]
    assert "Built Python services." not in sql["cover_letter"]
    assert python["cover_letter"] != sql["cover_letter"]


def test_summary_never_assigns_unrelated_work_to_an_employer():
    profile = context_profile()
    profile.facts.insert(
        0, Fact(id="hobby", category="project", text="Built a home telescope.", approved=True)
    )
    profile.facts.extend(
        [
            Fact(id="typescript", category="skill", text="TypeScript", approved=True),
            Fact(id="sql", category="skill", text="SQL", approved=True),
        ]
    )
    package = draft(profile, Job(title="Engineer", description="Example", required=["SQL"]))
    summary = package["profile_statement"]
    assert summary and "telescope" not in summary["text"]
    assert {"sql", "typescript", "labs", "sql-db"} == set(summary["fact_ids"])


def test_legacy_draft_can_be_inspected_but_needs_regeneration_to_publish():
    profile = tailoring_profile()
    package = draft(profile, Job(title="Engineer", description="Example"))
    package["schema_version"] = 1
    del package["emphasis_fact_ids"]
    result = review(package, profile)
    assert not result["passed"] and "Create and review a new draft" in result["errors"][0]


def test_empty_or_unexpected_export_manifest_never_passes(tmp_path):
    import json

    from careerkit.applications import verify_export

    for artifacts in ({}, {"../outside.pdf": "value"}):
        (tmp_path / "manifest.json").write_text(json.dumps({"artifacts": artifacts}))
        result = verify_export(tmp_path)
        assert not result["verified"] and result["checked"] == 0


def test_legacy_contact_annotations_present_once_and_preserve_source_evidence(tmp_path):
    from pathlib import Path

    from pypdf import PdfReader

    from careerkit.applications import approve_review, export_package
    from careerkit.storage import Store

    facts = [
        Fact(
            id="email-uri",
            category="link",
            text="mailto:alex@example.invalid?subject=Hello",
            approved=True,
        ),
        Fact(id="phone-uri", category="link", text="tel:+12025550123", approved=True),
        Fact(
            id="visible",
            category="contact",
            text="alex@example.invalid | +1 (202) 555-0123",
            approved=True,
        ),
        Fact(id="link", category="link", text="https://example.invalid/portfolio", approved=True),
        Fact(id="contact-two", category="link", text="tel:+12025550124", approved=True),
        Fact(id="python", category="skill", text="Python", approved=True),
    ]
    store = Store(tmp_path / "state")
    original = store.save_profile(Profile(name="Alex Example", facts=facts))
    profile = store.profile()
    job, _ = store.save_job(Job(title="Engineer", company="Fictional Team", description="Example"))
    package = store.save_package(job.id, draft(profile, job))
    assert package["resume"].count("alex@example.invalid") == 1
    assert package["resume"].count("555-0123") == 1
    assert package["resume"].count("+12025550124") == 1
    assert "tel:" not in package["resume"] and "mailto:" not in package["resume"]
    assert (
        package["resume"].split("## Portfolio")[1].strip() == "- https://example.invalid/portfolio"
    )
    assert set(package["selected_fact_ids"]) == {"visible", "link", "contact-two", "python"}
    assert profile == original == store.profile()
    assert package["profile"]["facts"] == [f.model_dump() for f in facts]
    store.save_review(job.id, package["version"], review(package, profile, job))
    approve_review(store, job.id, "Reviewed fictional package")
    path = Path(export_package(store, job.id)["directory"]) / "resume.pdf"
    pdf_text = PdfReader(path).pages[0].extract_text()
    assert pdf_text.count("alex@example.invalid") == 1
    assert "tel:" not in pdf_text and "+12025550124" in pdf_text

    # An explicit selection may omit visible text but still include its annotation.
    selected = draft(profile, job, ["email-uri", "phone-uri"])
    assert "## Contact" in selected["resume"] and "## Portfolio" not in selected["resume"]
    assert "+12025550123" in selected["resume"] and "alex@example.invalid" in selected["resume"]
    assert "subject" not in selected["resume"]
    assert review(selected, profile, job)["passed"]
