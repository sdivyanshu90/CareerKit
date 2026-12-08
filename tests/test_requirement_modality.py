"""Fictional requirement boundaries and modality; no live posting text."""

import pytest

from careerkit.jobs import parse_job


@pytest.mark.parametrize("prefix", ["Required: ", "Requirements\n- ", "Required skills\n"])
def test_optional_prose_keeps_qualifier_and_comma(prefix):
    sentence = "Python is preferred, not required."
    job = parse_job("Example\n" + prefix + sentence)
    assert not job.required
    assert job.preferred == [sentence]


@pytest.mark.parametrize(
    "sentence",
    [
        "Python required; Go preferred.",
        "Python is not preferred.",
        "Python is not required.",
    ],
)
def test_ambiguous_or_negated_modality_requires_review(sentence):
    job = parse_job("Example\nRequirements\n- " + sentence)
    assert not job.required and not job.preferred
    assert any("needs review" in warning for warning in job.warnings)
    assert sentence in job.description


def test_alternative_languages_not_split_into_mandatory_items():
    job = parse_job("Example\nRequired: Python or Go, with two years of experience")
    assert job.required == ["Python or Go, with two years of experience"]


def test_unheaded_prose_after_list_is_not_silently_captured():
    prose = "Our team participates in a variety of community events and enjoys working together to make our shared workplace welcoming and enjoyable."
    job = parse_job("Example\nNice to have\n- Python\n" + prose)
    assert job.preferred == ["Python"]
    assert any("Unclassified paragraph" in warning for warning in job.warnings)


def test_requirement_intro_and_bullets_survive():
    intro = "Deep fluency in at least one modern language and the ability to understand unfamiliar codebases are important to this role."
    job = parse_job(
        "Example\nRequired Skills\n" + intro + "\n- Writing maintainable tests.\nBenefits\n- Lunch."
    )
    assert job.required == [intro, "Writing maintainable tests."]


def test_policy_boundary_does_not_swallow_later_explicit_section():
    job = parse_job(
        "Example\nPreferred\n- Go\nWe are an equal opportunity employer.\n- Policy details\nRequired\n- Python"
    )
    assert job.preferred == ["Go"]
    assert job.required == ["Python"]


def test_policy_implementation_is_still_a_responsibility():
    job = parse_job("Example\nResponsibilities\n- Implement privacy policy controls in APIs.")
    assert job.responsibilities == ["Implement privacy policy controls in APIs."]


def test_labeled_hyphenated_paragraphs_keep_section_open():
    paragraphs = [
        "End-to-end ownership: A track record of designing dependable services and maintaining them through deployment, upgrades, and incident response.",
        "Client-ready communication: The ability to explain technical decisions clearly and collaborate with engineering teams on difficult integration problems.",
    ]
    job = parse_job("Example\nQualifications\n" + "\n".join(paragraphs))
    assert job.required == paragraphs


def test_responsibility_prose_after_bullets_is_retained():
    paragraph = "Roughly 70% building and shipping services, 20% architecture and technical debt, and 10% reviewing code and documenting decisions."
    job = parse_job("Example\nResponsibilities\n- Build APIs.\n" + paragraph)
    assert job.responsibilities == ["Build APIs.", paragraph]


def test_parenthetical_optional_modifier_is_not_whole_requirement_preference():
    sentence = "Cloud expertise (Python preferred): Experience operating cloud services and diagnosing reliability issues under production load."
    job = parse_job("Example\nRequirements\n- " + sentence)
    assert not job.required and not job.preferred
    assert any("Mixed qualification modality" in w for w in job.warnings)


@pytest.mark.parametrize("wording", ["preferable", "highly desirable", "desired"])
def test_optional_wording_variants(wording):
    sentence = f"Experience with SQL is {wording}."
    job = parse_job("Example\nRequirements\n- " + sentence)
    assert not job.required
    assert job.preferred == [sentence]


def test_highly_desired_heading_is_preferred():
    job = parse_job("Example\nRequirements\n- Python\nHighly Desired\n- SQL")
    assert job.required == ["Python"]
    assert job.preferred == ["SQL"]


@pytest.mark.parametrize(
    "heading,field", [("Requirements", "required"), ("Responsibilities", "responsibilities")]
)
def test_colon_in_short_bullet_does_not_end_section(heading, field):
    lines = ["SQL databases: Postgres or SQLite.", "Build services with tests."]
    job = parse_job("Example\n" + heading + "\n" + "\n".join("- " + line for line in lines))
    assert getattr(job, field) == lines
