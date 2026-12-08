import pytest

from careerkit.eligibility import india_route
from careerkit.models import Job


@pytest.mark.parametrize(
    ("place", "mode", "text", "expected"),
    [
        ("India", "remote", "Build APIs.", "eligible"),
        ("Hyderabad", "onsite", "We do not provide visa sponsorship.", "eligible"),
        ("Remote", "remote", "You can work from anywhere in the world.", "eligible"),
        ("Tokyo", "onsite", "We offer visa sponsorship.", "eligible"),
        ("London", "hybrid", "Relocation assistance is provided.", "unknown"),
        ("Remote", "remote", "Work with customers worldwide.", "unknown"),
        (
            "USA",
            "remote",
            "We only hire candidates authorized to work in the United States.",
            "ineligible",
        ),
        ("Worldwide", "remote", "Hiring worldwide except India.", "ineligible"),
        ("London", "onsite", "Visa sponsorship is available. We cannot sponsor visas.", "unknown"),
        ("Singapore", "onsite", "Visa sponsorship is available for senior roles only.", "unknown"),
        ("Remote", "remote", "We operate globally.", "unknown"),
        ("Indiana", "onsite", "Join a global team.", "unknown"),
        ("Berlin", "hybrid", "No visa sponsorship available.", "unknown"),
        (
            "United States",
            "remote",
            "We serve customers who work from anywhere in the world.",
            "unknown",
        ),
    ],
)
def test_advertised_access(place, mode, text, expected):
    result = india_route(Job(title="Engineer", location=place, arrangement=mode, description=text))
    assert result["status"] == expected
    assert result["evidence"]


def test_location_parent_region_and_skill_requirement():
    from careerkit.jobs import _locations_conflict

    assert not _locations_conflict("Mumbai, Maharashtra, India", "Mumbai, India")
    assert _locations_conflict("Mumbai, Maharashtra, India", "Pune, India")
    job = Job(
        title="Engineer",
        location="Mumbai, India",
        description="You must have experience with Linux.",
    )
    assert india_route(job)["status"] == "eligible"


def test_sponsored_role_with_body_location_only():
    job = Job(
        title="AI Engineer",
        description="This is an AI engineering role based in Tokyo. Visa sponsorship available.",
    )
    assert india_route(job)["route"] == "visa_sponsorship"


def test_worldwide_metadata_and_unrestricted_body_are_compatible():
    from careerkit.jobs import _locations_conflict

    assert not _locations_conflict(
        "Home based - Worldwide", "we have remote engineering roles in every time zone."
    )
    assert _locations_conflict(
        "Home based - Worldwide", "remote engineering roles within Europe only"
    )


def test_willingness_to_relocate_does_not_satisfy_current_city_requirement():
    job = Job(
        title="Engineer",
        location="Hyderabad, India",
        description="Candidates must currently live in Hyderabad.",
    )
    assert india_route(job)["route"] == "current_residence_required"
    assert india_route(job, "Mumbai")["status"] == "unknown"
    assert india_route(job, "Hyderabad")["status"] == "eligible"


@pytest.mark.parametrize(
    "description",
    [
        "Do we offer visa sponsorship?",
        "Visa sponsorship is available only for select candidates.",
        "We do not offer sponsorship. Other teams say visa sponsorship is available.",
    ],
)
def test_sponsorship_question_qualifier_or_denial_cannot_establish_access(description):
    job = Job(title="Engineer", location="Tokyo", arrangement="onsite", description=description)
    assert india_route(job)["status"] != "eligible"
