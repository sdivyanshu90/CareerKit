"""Adversarial matching and application regressions; all evidence is fictional."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from careerkit.applications import (
    approve_review,
    draft,
    export_package,
    profile_statement,
    review,
    verify_export,
)
from careerkit.matching import evaluate, location_matches, supports
from careerkit.models import Fact, Job, Preferences, Profile
from careerkit.profile import add_mapping, approve_mapping
from careerkit.storage import Store


@pytest.mark.parametrize(
    "text",
    [
        "No Python experience",
        "I have not used Python",
        "Never used Python",
        "Learning Python",
        "Interested in Python",
        "Python: no experience",
        "I haven't worked with Python",
        "Planning to learn Python",
    ],
)
def test_negative_and_aspirational_evidence_cannot_earn_skill_credit(text):
    p = Profile(facts=[Fact(category="skill", text=text, tags=["Python"], approved=True)])
    result = evaluate(p, Job(title="Engineer", description="Example", required=["Python"]))
    assert result["dimensions"]["required"] == 0
    assert not result["strong_matches"]
    assert not result["partial_matches"]


@pytest.mark.parametrize("term", ["Python 3.11", ".NET", "C++", "Node.js"])
def test_technical_punctuation_in_positive_evidence(term):
    p = Profile(facts=[Fact(category="skill", text=f"Built services using {term}.", approved=True)])
    assert (
        evaluate(p, Job(title="Engineer", description="Example", required=[term]))["dimensions"][
            "required"
        ]
        == 1
    )


@pytest.mark.parametrize("category", ["contact", "link"])
def test_incidental_contact_and_link_text_is_not_qualification(category):
    p = Profile(
        facts=[Fact(category=category, text="https://example.invalid/Python", approved=True)]
    )
    assert not evaluate(p, Job(title="Engineer", description="Example", required=["Python"]))[
        "strong_matches"
    ]


def context_profile():
    return Profile(
        name="Fictional Candidate",
        facts=[
            Fact(
                id="employer",
                category="experience",
                text="Engineer at Fictional Labs, 2020–2024",
                approved=True,
            ),
            Fact(
                id="achievement",
                category="achievement",
                text="Built Python APIs.",
                approved=True,
                parent_id="employer",
            ),
        ],
    )


def test_selected_achievement_carries_approved_employer_context():
    p = context_profile()
    package = draft(
        p, Job(title="Engineer", description="Example", required=["Python"]), ["achievement"]
    )
    assert set(package["selected_fact_ids"]) == {"achievement", "employer"}
    assert package["resume"].index("Engineer at Fictional Labs") < package["resume"].index(
        "Built Python APIs"
    )
    assert "Engineer at Fictional Labs" in package["cover_letter"]
    assert review(package, p)["passed"]
    p.facts[0].approved = False
    assert not review(package, p)["passed"]
    with pytest.raises(ValueError, match="parent"):
        draft(p, Job(title="Engineer", description="Example"), ["achievement"])


@pytest.mark.parametrize("parents", [("missing", None), ("b", "a")])
def test_parent_references_must_resolve_without_cycles(parents):
    with pytest.raises(ValidationError):
        Profile(
            facts=[
                Fact(id="a", category="experience", text="a", parent_id=parents[0]),
                Fact(id="b", category="achievement", text="b", parent_id=parents[1]),
            ]
        )


def test_changed_posting_and_fact_metadata_invalidate_review():
    p = context_profile()
    j = Job(title="Engineer", description="Example", required=["Python"])
    package = draft(p, j)
    j.required = ["Java"]
    assert not review(package, p, j)["passed"]
    p.facts[0].source_ref = "different evidence"
    assert not review(package, p)["passed"]


def test_tampered_requirement_report_is_rejected():
    p = context_profile()
    package = draft(p, Job(title="Engineer", description="Example", required=["Java"]))
    package["evaluation"]["score"] = 100
    package["improvements"] = []
    assert not review(package, p)["passed"]


def test_export_failure_never_publishes_partial_files(tmp_path, monkeypatch):
    p = context_profile()
    store = Store(tmp_path / "state")
    store.save_profile(p)
    job, _ = store.save_job(Job(title="Engineer", description="Example"))
    package = store.save_package(job.id, draft(p, job))
    store.save_review(job.id, package["version"], review(package, p))
    approve_review(store, job.id, "Fictional test approval")
    previous = export_package(store, job.id)
    old_files = {p.name: p.read_bytes() for p in Path(previous["directory"]).iterdir()}
    calls = []

    def failing_renderer(markdown, destination, **kwargs):
        calls.append(destination)
        if len(calls) == 2:
            raise ValueError("Simulated cover-letter render failure")
        destination.write_text("partial")
        return {"valid": True}

    monkeypatch.setattr("careerkit.documents.render_pdf", failing_renderer)
    with pytest.raises(ValueError, match="Simulated"):
        export_package(store, job.id)
    version_dir = Path(previous["directory"]).parent
    assert list(version_dir.iterdir()) == [Path(previous["directory"])]
    assert old_files == {p.name: p.read_bytes() for p in Path(previous["directory"]).iterdir()}


# --- F01/F09: bounded partial credit from evidence components -----------------


def test_partial_credit_is_bounded_and_deterministic():
    fact = Fact(category="experience", text="Built Python services.", approved=True)
    profile = Profile(facts=[fact])
    job = Job(
        title="Developer",
        description="Example",
        required=["Experience building Python services with Kubernetes and Terraform"],
    )
    result = evaluate(profile, job)
    row = result["requirements"][0]
    assert row["result"] == "partial"
    assert 0 < row["credit"] <= 0.5
    # Full-phrase support still earns strictly more than any partial credit.
    exact = evaluate(profile, Job(title="Developer", description="Example", required=["Python"]))
    assert exact["dimensions"]["required"] == 1
    assert exact["requirements"][0]["credit"] > row["credit"]
    # Deterministic: re-evaluation reproduces the same report exactly.
    assert evaluate(profile, job) == result


def test_unrelated_content_earns_no_credit():
    profile = Profile(
        facts=[Fact(category="experience", text="Experience baking bread.", approved=True)]
    )
    job = Job(
        title="Developer", description="Example", required=["Experience building Python services"]
    )
    result = evaluate(profile, job)
    assert result["dimensions"]["required"] == 0
    assert not result["partial_matches"]
    assert not result["strong_matches"]


def test_common_verb_alone_is_not_partial_evidence():
    profile = Profile(facts=[Fact(category="experience", text="Built things.", approved=True)])
    job = Job(
        title="Engineer",
        description="Example",
        required=["Experience building Kubernetes clusters"],
    )
    result = evaluate(profile, job)
    assert not result["partial_matches"]
    assert result["dimensions"]["required"] == 0


def test_distinctive_component_match_earns_partial_credit():
    profile = Profile(
        facts=[Fact(category="experience", text="Operated Kubernetes clusters.", approved=True)]
    )
    job = Job(
        title="Engineer",
        description="Example",
        required=["Experience operating Kubernetes clusters"],
    )
    result = evaluate(profile, job)
    assert result["partial_matches"]
    assert 0 < result["dimensions"]["required"] <= 0.5


# --- F08: negated and ambiguous dealbreakers ----------------------------------


@pytest.mark.parametrize(
    "description",
    [
        "This role has no on-call duties.",
        "There is no on-call rotation.",
        "This is an on-call-free role.",
    ],
)
def test_negated_excluded_phrases_are_not_hard_vetoes(description):
    profile = Profile(
        facts=[Fact(category="skill", text="Python", approved=True)],
        preferences=Preferences(dealbreakers=["on-call"]),
    )
    result = evaluate(profile, Job(title="Developer", description=description, required=["Python"]))
    assert result["dealbreakers"] == []
    assert result["negated_excluded_phrases"] == ["on-call"]
    assert result["eligible"] is not False


@pytest.mark.parametrize(
    "description",
    [
        "On-call duties are required for this role.",
        "This role includes on-call duties.",
    ],
)
def test_affirmed_excluded_phrase_is_a_hard_veto(description):
    profile = Profile(
        facts=[Fact(category="skill", text="Python", approved=True)],
        preferences=Preferences(dealbreakers=["on-call"]),
    )
    result = evaluate(profile, Job(title="Developer", description=description, required=["Python"]))
    assert result["dealbreakers"]
    assert result["eligible"] is False
    assert result["score"] == 0
    assert result["pre_constraint_score"] > 0


def test_ambiguous_excluded_phrase_is_uncertainty_not_a_veto():
    profile = Profile(
        facts=[Fact(category="skill", text="Python", approved=True)],
        preferences=Preferences(dealbreakers=["on-call"]),
    )
    job = Job(
        title="Developer",
        description="Candidates have asked whether on-call shifts are expected.",
        required=["Python"],
    )
    result = evaluate(profile, job)
    assert result["dealbreakers"] == []
    assert any(
        "on-call" in uncertainty and "ambiguous" in uncertainty
        for uncertainty in result["uncertainties"]
    )


# --- F06: tenure, degree and domain qualifications ----------------------------


def qualification(result, requirement):
    return next(q for q in result["qualifications"] if q["requirement"] == requirement)


def test_tenure_met_by_explicit_years_claim():
    profile = Profile(
        facts=[Fact(category="experience", text="5 years of Python experience.", approved=True)]
    )
    job = Job(
        title="Engineer", description="Example", required=["At least 3 years of Python experience"]
    )
    result = evaluate(profile, job)
    assert qualification(result, "At least 3 years of Python experience")["state"] == "met"
    assert result["qualification_eligibility"] == "met"


def test_tenure_unmet_when_explicit_claim_is_below_minimum():
    profile = Profile(
        facts=[Fact(category="experience", text="2 years of experience.", approved=True)]
    )
    job = Job(title="Engineer", description="Example", required=["5+ years of experience"])
    result = evaluate(profile, job)
    assert qualification(result, "5+ years of experience")["state"] == "unmet"
    assert result["qualification_eligibility"] == "unmet"
    assert result["eligible"] is False


def test_tenure_not_inferred_from_date_ranges_or_overlapping_jobs():
    profile = Profile(
        facts=[
            Fact(
                category="experience", text="Engineer at Fictional Labs, 2020–2022.", approved=True
            ),
            Fact(category="experience", text="Engineer at Fictional Co, 2021–2023.", approved=True),
        ]
    )
    job = Job(title="Engineer", description="Example", required=["5+ years of experience"])
    result = evaluate(profile, job)
    row = qualification(result, "5+ years of experience")
    assert row["state"] == "unknown"
    assert row["evidence_ids"] == []


def test_degree_met_and_unmet_states():
    profile = Profile(
        facts=[
            Fact(
                category="education",
                text="BSc Computer Science, Fictional University, 2021.",
                approved=True,
            )
        ]
    )
    bachelor = evaluate(
        profile,
        Job(
            title="Engineer",
            description="Example",
            required=["Bachelor's degree in Computer Science"],
        ),
    )
    assert qualification(bachelor, "Bachelor's degree in Computer Science")["state"] == "met"
    master = evaluate(
        profile, Job(title="Engineer", description="Example", required=["Master's degree"])
    )
    assert qualification(master, "Master's degree")["state"] == "unmet"
    assert master["qualification_eligibility"] == "unmet"


def test_degree_field_mismatch_is_not_treated_as_equivalent():
    profile = Profile(
        facts=[
            Fact(
                category="education",
                text="BSc Computer Science, Fictional University, 2021.",
                approved=True,
            )
        ]
    )
    job = Job(
        title="Engineer", description="Example", required=["Bachelor's degree in Mathematics"]
    )
    result = evaluate(profile, job)
    assert qualification(result, "Bachelor's degree in Mathematics")["state"] == "unmet"


def test_adjacent_domains_are_not_equivalent():
    profile = Profile(
        facts=[
            Fact(category="experience", text="Retail inventory experience.", approved=True),
            Fact(category="experience", text="Security operations experience.", approved=True),
            Fact(
                category="experience",
                text="Experience building JavaScript applications.",
                approved=True,
            ),
        ]
    )
    financial = evaluate(
        profile,
        Job(title="Analyst", description="Example", required=["Experience in financial services"]),
    )
    assert qualification(financial, "Experience in financial services")["state"] != "met"
    assert financial["qualification_eligibility"] != "met"
    dlp = evaluate(
        profile,
        Job(title="Analyst", description="Example", required=["Experience in enterprise DLP"]),
    )
    assert qualification(dlp, "Experience in enterprise DLP")["state"] != "met"
    # JavaScript evidence must not satisfy a Java requirement.
    java = evaluate(profile, Job(title="Engineer", description="Example", required=["Java"]))
    assert not java["strong_matches"]
    assert java["dimensions"]["required"] == 0


def test_qualifications_are_separate_from_weighted_fit():
    profile = Profile(
        facts=[Fact(category="experience", text="Built Python services.", approved=True)]
    )
    job = Job(
        title="Engineer",
        description="Example",
        required=["Python", "5+ years of experience"],
    )
    result = evaluate(profile, job)
    # Weighted fit reflects the Python match; the unverified tenure is kept
    # out of the score and reported separately as unknown eligibility.
    assert result["dimensions"]["required"] > 0
    assert result["qualification_eligibility"] == "unknown"
    assert result["eligible"] is not False
    assert qualification(result, "5+ years of experience")["state"] == "unknown"


# --- N02/N03: phrase-scoped polarity and alias evidence -----------------------


def test_denied_alias_tag_cannot_earn_positive_credit():
    p = Profile(
        facts=[Fact(category="skill", text="Did not use JS.", tags=["JavaScript"], approved=True)]
    )
    result = evaluate(p, Job(title="Engineer", description="Example", required=["JavaScript"]))
    assert result["dimensions"]["required"] == 0
    assert not result["strong_matches"]
    assert not result["partial_matches"]


def test_positive_alias_tag_maps_without_synthetic_requirement_text():
    p = Profile(
        facts=[
            Fact(
                category="skill",
                text="Built browser dashboards with JS.",
                tags=["JavaScript"],
                approved=True,
            )
        ]
    )
    result = evaluate(p, Job(title="Engineer", description="Example", required=["JavaScript"]))
    assert result["dimensions"]["required"] == 1
    assert result["requirements"][0]["result"] == "match"


@pytest.mark.parametrize(
    ("text", "requirement"),
    [
        ("Built machine learning models.", "machine learning"),
        ("Built Python services without downtime.", "Python"),
        ("Delivered Python tooling with no on-call rotation.", "Python"),
    ],
)
def test_positive_assertions_survive_unrelated_denial_or_domain_words(text, requirement):
    assert supports(text, requirement)


@pytest.mark.parametrize(
    ("text", "requirement"),
    [
        ("Learning Python.", "Python"),
        ("Interested in machine learning.", "machine learning"),
        ("Did not build Python services.", "Python"),
    ],
)
def test_aspiration_and_denial_stay_negative(text, requirement):
    assert not supports(text, requirement)


# --- N08: duplicate requirements and G06: seniority preference honesty --------


@pytest.mark.parametrize("repeats", [2, 9])
def test_repeated_identical_requirements_do_not_inflate_fit(repeats):
    p = Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    base = evaluate(p, Job(title="Engineer", description="Example", required=["Python", "Rust"]))
    dup = evaluate(
        p,
        Job(
            title="Engineer",
            description="Example",
            required=["Python"] * repeats + ["Rust"],
        ),
    )
    assert dup["score"] == base["score"] == 17.5
    assert dup["dimensions"]["required"] == base["dimensions"]["required"]
    assert dup["requirements"][0]["occurrences"] == repeats
    assert any("weighted once" in u and "Python" in u for u in dup["uncertainties"])


def test_distinct_requirement_variants_remain_distinct():
    p = Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    result = evaluate(
        p,
        Job(
            title="Engineer",
            description="Example",
            required=["Python", "3+ years of Python experience"],
        ),
    )
    assert [r["requirement"] for r in result["requirements"]] == [
        "Python",
        "3+ years of Python experience",
    ]
    assert result["requirements"][0]["occurrences"] == 1


def test_seniority_points_are_labeled_preference_alignment():
    p = Profile(preferences=Preferences(seniority="senior"))
    result = evaluate(
        p,
        Job(title="Senior Engineer", description="Example", seniority="senior"),
    )
    assert result["points"]["seniority"] == 10.0
    assert any("preference alignment" in u for u in result["uncertainties"])


# --- G04/G05: saved assessment contract ---------------------------------------


def seniority_profile():
    return Profile(preferences=Preferences(seniority="senior"))


def test_assessment_separates_completeness_evidence_and_preference_points():
    result = evaluate(
        seniority_profile(),
        Job(title="Senior Engineer", description="Example", seniority="senior"),
    )
    assessment = result["assessment"]
    # Seniority points are preference alignment; no evidence sections exist.
    assert assessment["preference_points"] == 10.0
    assert assessment["evidence_points"] == 0
    assert assessment["evidence_dimensions"] == ["required", "preferred", "experience"]
    assert sorted(assessment["preference_dimensions"]) == [
        "compensation",
        "direction",
        "location",
        "seniority",
    ]
    # One comparable facet (seniority) was assessed; the missing requirements
    # section is the one named gap, so completeness is 0.5, not 1.0.
    assert assessment["completeness"] == 0.5
    assert assessment["completeness_gaps"] == ["required requirements"]
    # The headline score stays the documented weighted sum.
    assert result["score"] == 10.0


def test_completeness_names_unknown_required_qualifications_as_gaps():
    p = Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    result = evaluate(
        p,
        Job(
            title="Engineer",
            description="Example",
            required=["Python", "5+ years of Python experience"],
        ),
    )
    assessment = result["assessment"]
    assert any(
        gap.startswith("qualification: 5+ years of Python experience")
        for gap in assessment["completeness_gaps"]
    )
    assert 0 < assessment["completeness"] < 1


def test_inapplicable_facets_are_not_completeness_gaps():
    p = Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    result = evaluate(p, Job(title="Engineer", description="Example", required=["Python"]))
    assessment = result["assessment"]
    assert assessment["completeness"] == 1.0
    assert assessment["completeness_gaps"] == []
    assert assessment["evidence_points"] >= assessment["preference_points"]


# --- N21: malformed weights fail as validation, not as a crash -----------------


def test_scalar_weights_json_raises_value_error_not_type_error():
    p = Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    job = Job(title="Engineer", description="Example", required=["Python"])
    with pytest.raises(ValueError):
        evaluate(p, job, weights=42)
    with pytest.raises(ValueError):
        evaluate(p, job, weights="required")


# --- N07: structured location identity ---------------------------------------


@pytest.mark.parametrize(
    ("job_location", "preference", "expected"),
    [
        ("York, UK", ["York"], True),
        ("New York, NY", ["York"], False),
        ("New York City, NY", ["New York"], True),
        ("New York, NY", ["New York City"], False),
        ("Remote - India", ["India"], True),
        ("Indiana, US", ["India"], False),
        ("Bengaluru, Karnataka, India", ["Bengaluru"], True),
        ("Bengaluru, Karnataka, India", ["Bengaluru Rural"], False),
    ],
)
def test_location_matching_uses_complete_components(job_location, preference, expected):
    assert location_matches(job_location, preference) is expected


def test_location_preference_does_not_accept_substring_city():
    p = Profile(
        facts=[Fact(category="skill", text="Python", approved=True)],
        preferences=Preferences(locations=["York"]),
    )
    result = evaluate(
        p,
        Job(
            title="Engineer",
            description="Example",
            location="New York, NY",
            required=["Python"],
        ),
    )
    assert result["dimensions"]["location"] == 0


# --- N05: document-specific coverage -----------------------------------------


def rust_selection_profile():
    return Profile(
        facts=[
            Fact(id="python", category="skill", text="Python", approved=True),
            Fact(id="rust", category="skill", text="Rust", approved=True),
        ]
    )


def test_document_coverage_uses_only_explicitly_selected_facts():
    p = rust_selection_profile()
    job = Job(title="Rust Engineer", description="Example", required=["Rust"])
    package = draft(p, job, ["python"])
    assert "Rust" not in package["resume"]
    assert package["evaluation"]["requirements"][0]["result"] == "match"
    coverage = package["document_coverage"]["requirements"][0]
    assert coverage["result"] == "missing or unverified"
    assert coverage["evidence_ids"] == []


def test_review_flags_letter_emphasis_gaps_with_full_documents():
    p = rust_selection_profile()
    job = Job(title="Rust Engineer", description="Example", required=["Rust"])
    package = draft(p, job, ["python"])
    result = review(package, p, job)
    assert result["passed"]
    assert any("does not" in w and "carry" in w for w in result["warnings"])
    assert any("Rust" in w and "omitted from this letter" in w for w in package["improvements"])


def test_selecting_covering_evidence_resolves_letter_coverage():
    p = rust_selection_profile()
    job = Job(title="Rust Engineer", description="Example", required=["Rust"])
    package = draft(p, job, ["rust"])
    result = review(package, p, job)
    assert result["passed"]
    assert not any("letter does not" in w for w in result["warnings"])


# --- G08: typed review findings ------------------------------------------------


def test_review_findings_are_typed_and_resolve_without_noise():
    p = rust_selection_profile()
    job = Job(title="Rust Engineer", description="Example", required=["Rust"])
    omitted = review(
        draft(p, job, ["python"]),
        p,
        job,
    )
    editorial = [f for f in omitted["findings"] if f["type"] == "editorial"]
    assert any(f["evidence"] == "letter_emphasis:Rust" for f in editorial)
    assert all(f["state"] == "open" for f in omitted["findings"])
    resolved = review(draft(p, job, ["rust"]), p, job)
    assert not any(f["evidence"].startswith("letter_emphasis") for f in resolved["findings"])


# --- G04/G07: reviewed mappings and the paraphrase ledger ----------------------


def mapping_profile():
    return Profile(
        facts=[Fact(id="go", category="skill", text="Built Go services.", approved=True)]
    )


def test_approved_full_mapping_earns_evidence_without_synthetic_text():
    p = mapping_profile()
    job = Job(title="Engineer", description="Example", required=["Golang"])
    assert evaluate(p, job)["dimensions"]["required"] == 0
    staged = add_mapping(p, "Golang", "go", "full", "Same language")
    entry_id = staged.mappings[-1].id
    approved = approve_mapping(staged, entry_id)
    result = evaluate(approved, job)
    assert result["requirements"][0]["result"] == "match"
    # Denial still wins: a mapping cannot override the fact's own refusal.
    denied = Profile(
        facts=[Fact(id="no-js", category="skill", text="Never used JS.", approved=True)]
    )
    staged_denied = add_mapping(denied, "JavaScript", "no-js")
    reviewed_denied = approve_mapping(staged_denied, staged_denied.mappings[-1].id)
    still_denied = evaluate(
        reviewed_denied, Job(title="Engineer", description="E", required=["JavaScript"])
    )
    assert still_denied["requirements"][0]["result"] == "missing or unverified"


def test_partial_mapping_earns_no_credit_but_is_surfaced():
    staged = add_mapping(mapping_profile(), "Rust", "go", "partial", "Systems experience")
    reviewed = approve_mapping(staged, staged.mappings[-1].id)
    result = evaluate(reviewed, Job(title="Engineer", description="E", required=["Rust"]))
    assert result["dimensions"]["required"] == 0
    assert any(
        "partial mapping earns no credit" in u and "Rust" in u for u in result["uncertainties"]
    )


def test_explicit_selection_excludes_unselected_mapping_from_document_coverage():
    p = Profile(
        facts=[
            Fact(id="go", category="skill", text="Built Go services.", approved=True),
            Fact(id="python", category="skill", text="Built Python services.", approved=True),
        ]
    )
    staged = add_mapping(p, "Golang", "go")
    reviewed = approve_mapping(staged, staged.mappings[-1].id)
    package = draft(
        reviewed, Job(title="Engineer", description="E", required=["Golang"]), ["python"]
    )
    assert "Built Go services." not in package["resume"]
    coverage = package["document_coverage"]["requirements"][0]
    assert coverage["result"] == "missing or unverified"


def test_paraphrase_guards_letter_usage_and_cascading_revocation():
    from careerkit.applications import review as pkg_review
    from careerkit.profile import add_paraphrase, approve_paraphrase, revoke

    p = Profile(
        facts=[
            Fact(
                id="team",
                category="experience",
                text="Led a team of 5 engineers, shipping 12 releases in 2024.",
                approved=True,
            )
        ]
    )
    with pytest.raises(ValueError, match="changes numbers"):
        add_paraphrase(p, "team", "Guided a squad of six engineers.")
    staged = add_paraphrase(
        p, "team", "Guided a team of 5 engineers to ship 12 releases during 2024."
    )
    entry_id = staged.paraphrases[-1].id
    approved = approve_paraphrase(staged, entry_id)
    job = Job(title="Engineering Lead", description="Example", required=["engineering"])
    package = draft(approved, job)
    assert "Guided a team of 5 engineers" in package["cover_letter"]
    claim = package["claims"][0]
    assert claim["text"].startswith("Led a team of 5")
    assert claim["displayed_text"].startswith("Guided")
    checks = pkg_review(package, approved, job)
    assert any(f["evidence"] == "paraphrase:team" for f in checks["findings"])
    # Revoking the fact cascades: no judged paraphrase survives revocation.
    assert all(not entry.approved for entry in revoke(approved, ["team"]).paraphrases)


def test_profile_correction_resets_mapping_and_paraphrase_approvals():
    from careerkit.profile import load_correction

    staged = add_mapping(mapping_profile(), "Golang", "go")
    entry_id = staged.mappings[-1].id
    approved = approve_mapping(staged, entry_id)
    incoming = approved.model_copy(deep=True)
    next(f for f in incoming.facts if f.id == "go").text = "Built Go microservices."
    corrected = load_correction(approved, incoming)
    assert all(not entry.approved for entry in corrected.mappings)


# --- F07/F16/F18: document hierarchy, artifact manifest, research record -------


def hierarchy_profile():
    return Profile(
        facts=[
            Fact(
                id="employer",
                category="experience",
                text="Engineer at Fictional Labs, 2020-2022",
                approved=True,
            ),
            Fact(
                id="achievement",
                category="achievement",
                text="Built Python APIs",
                parent_id="employer",
                approved=True,
            ),
        ]
    )


def test_resume_renders_employer_groups_as_subheadings():
    package = draft(
        hierarchy_profile(), Job(title="Engineer", description="E", required=["Python"])
    )
    assert "\n### Engineer at Fictional Labs, 2020-2022" in package["resume"]
    assert "\n- Built Python APIs" in package["resume"]


# --- F20 iteration nine: grounded Profile statement and metric splits ----------


def ab_profile():
    employer = Fact(
        category="experience", text="Engineer at Fictional Labs, 2020-2024", approved=True
    )
    return Profile(
        name="Fictional Candidate",
        facts=[
            Fact(category="skill", text="Python and Go", approved=True),
            employer,
            Fact(
                category="achievement",
                text=(
                    "Built SQL pipelines handling 12k events daily and "
                    "cut alert noise by a documented 40 percent."
                ),
                parent_id=employer.id,
                approved=True,
            ),
        ],
    )


def test_profile_statement_is_grounded_traced_and_rendered():
    profile = ab_profile()
    job = Job(title="Engineer", description="E", required=["Python", "SQL"])
    package = draft(profile, job)
    statement = package["profile_statement"]
    assert statement is not None
    # Composed only from the document's facts: traceable ids and no invented numbers.
    assert set(statement["fact_ids"]) <= set(package["selected_fact_ids"])
    import re

    numbers = set(re.findall(r"\d+(?:\.\d+)?", statement["text"]))
    source_numbers = set(
        re.findall(r"\d+(?:\.\d+)?", " ".join(fact.text for fact in profile.facts))
    )
    assert numbers <= source_numbers
    assert "## Profile" in package["resume"]
    assert statement["text"] in package["resume"]


def test_profile_statement_absent_when_structure_is_incomplete():
    sparse = Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    assert profile_statement(sparse) is None
    package = draft(sparse, Job(title="Engineer", description="E", required=["Python"]))
    assert package["profile_statement"] is None
    assert "## Profile" not in package["resume"]


def test_letter_merges_achievement_clauses_into_one_coherent_bullet():
    profile = ab_profile()
    job = Job(title="Engineer", description="E", required=["SQL"])
    package = draft(profile, job)
    letter = package["cover_letter"]
    # v11: gerund merge yields one coherent tagged bullet; no fragmented
    # continuation line, no skill restatement.
    assert (
        "- For SQL: Engineer at Fictional Labs, 2020-2024 — Built SQL pipelines "
        "handling 12k events daily, cutting alert noise by a documented 40 percent."
    ) in letter
    assert "- cut alert noise" not in letter
    assert "- Python and Go" not in letter and "- SQL and Kubernetes" not in letter
    # Every number in the letter is verbatim from an included fact.
    import re

    letter_numbers = set(re.findall(r"\d+(?:\.\d+)?", letter))
    source_numbers = set(
        re.findall(r"\d+(?:\.\d+)?", " ".join(fact.text for fact in profile.facts))
    )
    assert letter_numbers <= source_numbers


def test_review_equality_covers_the_new_letter_and_statement_fields():
    profile = ab_profile()
    job = Job(title="Engineer", description="E", required=["Python"])
    package = draft(profile, job)
    assert review(package, profile, job)["passed"]


def test_export_writes_artifact_manifest_and_verify_proves_tampering(tmp_path):
    import json as _json

    store = Store(tmp_path / "manifest-state")
    profile = store.save_profile(hierarchy_profile())
    job, _ = store.save_job(Job(title="Engineer", description="E", required=["Python"]))
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(
        job.id,
        package["version"],
        review(package, profile, job),
    )
    approve_review(store, job.id, "Fictional test approval")
    exported = export_package(store, job.id)
    check = verify_export(exported["directory"])
    assert check["verified"]
    manifest = _json.loads((Path(exported["directory"]) / "manifest.json").read_text())
    assert "resume.md" in manifest["artifacts"]
    # One flipped byte is provable, not silently trusted.
    target = Path(exported["directory"]) / "resume.md"
    target.write_text(target.read_text() + "\nEdited after export")
    assert not verify_export(exported["directory"])["verified"]


def test_interview_prep_carries_a_research_record_template():
    from careerkit.interview import prepare

    prep = prepare(hierarchy_profile(), Job(title="Engineer", description="E", required=["Python"]))
    assert "Research record" in prep
    assert "SOURCE FACT" in prep and "HYPOTHESIS" in prep
