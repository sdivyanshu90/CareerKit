"""Executable failure register. Strict xfail: fixes must remove the marker.

All evidence is fictional. These are unmet acceptance assertions, not passing
behavior tests. See docs/failure-register.md for scope and remediation.
"""

from careerkit.applications import draft, review
from careerkit.jobs import parse_job
from careerkit.matching import evaluate
from careerkit.models import Fact, Job, Preferences, Profile
from careerkit.storage import Store


def candidate():
    return Profile(
        name="Fictional Candidate",
        facts=[
            Fact(category="experience", text="Built Python services.", approved=True),
            Fact(category="experience", text="Designed SQL databases.", approved=True),
        ],
    )


def test_semantically_supported_requirement_receives_some_credit():
    job = Job(
        title="Developer", description="Example", required=["Experience building Python services"]
    )
    result = evaluate(candidate(), job)
    assert result["score"] > 0
    assert result["dimensions"]["required"] == 0.5
    assert result["requirements"][0]["result"] == "partial"
    assert result["requirements"][0]["components"]["matched"] == ["python", "service"]


def test_default_selection_responds_to_distinct_requirements():
    profile = candidate()
    python = draft(profile, Job(title="Python", description="Example", required=["Python"]))
    sql = draft(profile, Job(title="SQL", description="Example", required=["SQL"]))
    # Emphasis differs by requirement even though renders are evidence-complete.
    assert set(python["emphasis_fact_ids"]) != set(sql["emphasis_fact_ids"])


def test_negated_dealbreaker_is_not_a_positive_conflict():
    profile = candidate()
    profile.preferences.dealbreakers = ["on-call"]
    job = Job(title="Developer", description="This role has no on-call duties.")
    result = evaluate(profile, job)
    assert result["dealbreakers"] == []
    assert result["negated_excluded_phrases"] == ["on-call"]
    assert result["eligible"] is not False


def test_generic_experience_word_is_not_skill_evidence():
    profile = Profile(
        facts=[Fact(category="experience", text="Experience baking bread.", approved=True)]
    )
    job = Job(
        title="Engineer",
        description="Example",
        required=["Experience operating Kubernetes clusters"],
    )
    result = evaluate(profile, job)
    assert result["partial_matches"] == []
    assert result["dimensions"]["required"] == 0
    assert result["score"] == 0


def test_review_invalidates_stale_evaluation_after_constraint_change():
    profile = candidate()
    job = Job(title="Developer", description="Example", arrangement="onsite")
    package = draft(profile, job)
    profile.preferences = Preferences(remote="remote", hard_remote=True)
    assert not review(package, profile, job)["passed"]


def test_reimport_exposes_changed_posting(tmp_path):
    store = Store(tmp_path / "state")
    original = Job(
        title="Developer", description="Python required", source_url="https://example.org/jobs/1"
    )
    saved, _ = store.save_job(original)
    changed = original.model_copy(update={"description": "Java required", "required": ["Java"]})
    returned, created = store.save_job(changed)
    assert not created
    assert returned.id == saved.id
    # Accept either an updated snapshot or an explicit conflict warning, not silent staleness.
    assert returned.description == changed.description or any(
        "changed" in w.lower() for w in returned.warnings
    )


def test_job_reimport_includes_warning_contract_and_keeps_freshness_separate(tmp_path):
    store = Store(tmp_path / "state")
    profile = store.save_profile(
        Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    )
    job, created = store.save_job(
        Job(title="Engineer", description="Fictional role", source_url="https://example.org/jobs/1")
    )
    result = evaluate(profile, job)
    store.save_assessment(job.id, result)
    # Same logical posting arrives again (only retrieval timestamp differs).
    same = job.model_copy(update={"retrieved_at": job.retrieved_at + "Z"})
    returned, created_again = store.save_job(same)
    assert created and not created_again and returned.id == job.id
    history = store.history(job.id)
    assert any("re-checked" in event["note"] for event in history)
    # Freshness did not disturb the saved contract: content digest unchanged.
    assert store.verify_assessment(job.id)["status"] == "verified"


def test_explicit_optional_qualification_not_promoted_to_required():
    job = parse_job("Example\nRequirements\n- Python is preferred, not required.")
    assert not job.required
    assert job.preferred


def test_policy_paragraph_not_classified_as_preferred_skill():
    policy = "We are an equal opportunity employer and consider applicants without regard to their background, identity, or personal circumstances."
    job = parse_job(f"Example\nNice to have\n- Python\n{policy}")
    assert policy not in job.preferred
