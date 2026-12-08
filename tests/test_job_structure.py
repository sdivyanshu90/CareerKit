"""Fictional structural regressions for responsibilities and geography (F04/F05/F12/F13)."""

from careerkit import jobs
from careerkit.jobs import parse_job


def test_omitted_responsibilities_html_paragraphs_retained():
    job = parse_job(
        "<h2>Responsibilities</h2><p>Build APIs.</p><p>Deploy services.</p>"
        "<h2>Requirements</h2><ul><li>Python</li></ul>"
    )
    assert job.responsibilities == ["Build APIs.", "Deploy services."]
    assert job.required == ["Python"]


def test_omitted_responsibilities_short_plain_paragraphs_retained():
    job = parse_job("Example\nResponsibilities\nBuild APIs.\nDeploy services.")
    assert job.responsibilities == ["Build APIs.", "Deploy services."]


def test_wrapped_bullet_continuation_retained():
    job = parse_job(
        "Engineer\nRequirements\n- Experience building services in Python and\n"
        "  SQL databases.\n- Linux"
    )
    assert job.required == ["Experience building services in Python and SQL databases.", "Linux"]


def test_html_structure_preserves_wording_and_list_members():
    job = parse_job(
        "<h2>Requirements</h2><ul><li><span>Experience building services in Python "
        "and SQL databases.</span></li><li>Linux</li></ul>"
    )
    assert job.required == ["Experience building services in Python and SQL databases.", "Linux"]
    assert "Experience building services in Python and SQL databases." in job.description


def test_responsibilities_under_what_you_will_do_not_in_requirements():
    job = parse_job(
        "Example\nWhat You Will Do\n- Build APIs.\n- Review code.\nRequirements\n- Python"
    )
    assert job.responsibilities == ["Build APIs.", "Review code."]
    assert job.required == ["Python"]
    assert "Build APIs." not in job.required


def test_duty_language_under_requirements_flagged_not_required():
    sentence = (
        "You will build and maintain dependable services that serve many customers "
        "across different regions and time zones every day."
    )
    job = parse_job(f"Example\nRequirements\n{sentence}")
    assert sentence not in job.required
    assert any("Duty language under requirements" in w for w in job.warnings)
    assert sentence in job.description


def test_policy_contamination_after_preferred_bullet_blocked():
    policy = (
        "All qualified applicants will receive consideration for employment without regard "
        "to race, color, religion, sex, sexual orientation, gender identity, national origin, "
        "disability, or veteran status and will not be discriminated against."
    )
    job = parse_job(f"Example\nNice to have\n- Python\n{policy}")
    assert job.preferred == ["Python"]
    assert policy not in job.preferred
    assert policy in job.description


def test_policy_contamination_intro_not_promoted():
    policy = (
        "All qualified applicants will receive consideration for employment without regard "
        "to race, color, religion, sex, sexual orientation, gender identity, national origin, "
        "disability, or veteran status and will not be discriminated against."
    )
    job = parse_job(f"Example\nNice to have\n{policy}\n- Go")
    # The policy paragraph itself is not a skill and the following bullet is
    # not silently promoted after a policy boundary; it is preserved for review.
    assert policy not in job.preferred
    assert "Go" not in job.preferred
    assert any("Go" in w for w in job.warnings)


def test_policy_html_paragraph_not_a_preferred_skill():
    job = parse_job(
        "<h2>Preferred</h2><ul><li>Go</li></ul>"
        "<p>We are an equal opportunity employer and consider applicants without regard "
        "to their background, identity, or personal circumstances.</p>"
    )
    assert job.preferred == ["Go"]
    assert all(
        "equal opportunity employer" not in item
        for item in job.preferred + job.required + job.responsibilities
    )


def test_policy_implementation_still_a_responsibility():
    job = parse_job("Example\nResponsibilities\n- Implement privacy policy controls in APIs.")
    assert job.responsibilities == ["Implement privacy policy controls in APIs."]


def test_unknown_heading_bullets_flagged_not_treated_as_requirements():
    culture = (
        "Our Team Culture\n- Help each other and contribute to a supportive workplace "
        "environment that values belonging and inclusion at every level of the organization."
    )
    job = parse_job(f"Example\nRequirements\n- Python\n{culture}")
    assert job.required == ["Python"]
    assert any("Unclassified section" in w and "Our Team Culture" in w for w in job.warnings)
    assert any("Help each other" in w for w in job.warnings)


def test_explicit_optional_and_mixed_modality_preserved():
    optional = parse_job("Example\nRequirements\n- Python is preferred, not required.")
    assert not optional.required
    assert optional.preferred == ["Python is preferred, not required."]

    mixed = parse_job("Example\nRequirements\n- Python required; Go preferred.")
    assert not mixed.required and not mixed.preferred
    assert any("Mixed qualification modality" in w for w in mixed.warnings)


def test_geography_conflict_global_remote_vs_brazil():
    raw = {
        "id": 99,
        "title": "Fictional DevOps Engineer",
        "company_name": "Fictional Inc",
        "location": {"name": "Global Remote"},
        "content": (
            "<p>Remote within Brazil. Must be based in Brazil.</p><p>Requirements: Python.</p>"
        ),
        "absolute_url": "https://boards.greenhouse.io/fictional/jobs/99",
    }
    job = jobs._greenhouse_job(raw, "fictional")
    assert job.location is None
    assert job.arrangement == "unknown"
    assert any("Location conflict" in w and "Global Remote" in w for w in job.warnings)
    assert any("Brazil" in w for w in job.warnings)
    assert any("eligibility unknown until resolved" in w for w in job.warnings)
    assert any("does not establish eligible countries" in w for w in job.warnings)
    assert "Brazil" in job.description


def test_geography_conflict_manual_location_label_vs_body():
    job = parse_job(
        "Engineer\nLocation: Global Remote\n"
        "Remote within Brazil. Must be based in Brazil.\nRequirements\n- Python"
    )
    assert job.location is None
    assert job.arrangement == "unknown"
    assert any("Location conflict" in w and "Global Remote" in w for w in job.warnings)
    assert any("Brazil" in w for w in job.warnings)


def test_geography_compatible_no_conflict():
    job = parse_job("Engineer\nLocation: Brazil. Must be based in Brazil.\nRequirements\n- Python")
    assert job.location is not None
    assert "Brazil" in job.location
    assert not any("Location conflict" in w for w in job.warnings)


def test_geography_bare_remote_separates_arrangement_from_eligibility():
    raw = {
        "id": 100,
        "title": "Fictional Engineer",
        "company_name": "Fictional Inc",
        "location": {"name": "Remote"},
        "content": "<p>Remote within Brazil. Must be based in Brazil.</p><p>Requirements: Python.</p>",
        "absolute_url": "https://boards.greenhouse.io/fictional/jobs/100",
    }
    job = jobs._greenhouse_job(raw, "fictional")
    assert job.arrangement == "remote"
    assert any("retained separately" in w and "Brazil" in w for w in job.warnings)
    assert any("does not establish eligible countries" in w for w in job.warnings)


# --- N04: wrapped requirements, marker restarts and unresolved spans ----------


def test_bullet_marker_restart_after_connector_is_a_wrap():
    job = parse_job(
        "Engineer\nRequirements\n- Experience building services in Python and\n"
        "- SQL databases.\n- Linux\n"
    )
    assert job.required == [
        "Experience building services in Python and SQL databases.",
        "Linux",
    ]


def test_paragraph_wrap_joins_and_stray_lines_are_not_silent():
    job = parse_job(
        "Engineer\nRequirements\nExperience building services in Python and\n"
        "SQL databases.\nChristmas\nLinux\n"
    )
    # The wrapped qualification survives complete; genuinely ambiguous lines
    # are retained as explicit unresolved records, never dropped silently.
    assert any(
        r.startswith("Experience building services in Python and") and "SQL databases." in r
        for r in job.required
    )
    assert any("Christmas" in w for w in job.warnings)
    assert any("Linux" in w for w in job.warnings)


def test_recognized_benefits_section_still_terminates_after_connector_merge():
    job = parse_job("Engineer\nRequirements\n- Python and\n  SQL\nBenefits\n- Linux\n")
    assert job.required == ["Python and SQL"]
    assert not any("Linux" in r for r in job.required)


def test_plain_text_technical_headings_keep_preference_and_duties_separate():
    job = parse_job(
        "Engineer\nRequired Technical Skills\n- Python\nNice to have skills\n- Go\nResponsibilities\n- Build services"
    )
    assert job.required == ["Python"]
    assert job.preferred == ["Go"]
