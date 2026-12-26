"""Fictional single-form suggestions, verified against the real portal planner."""

import json
from pathlib import Path

import pytest
from test_portal import build, portal_fixture

from careerkit.models import Fact
from careerkit.portal import FormAction, FormField, submission_context
from careerkit.portal_mapping import suggest_mapping


@pytest.fixture
def example(tmp_path):
    case = portal_fixture(tmp_path)
    case.context = submission_context(
        case.store, case.job.id, case.package["version"], case.export_dir
    )
    case.descriptor.fields = case.descriptor.fields[:5]
    return case


def suggest(case):
    return suggest_mapping(
        case.descriptor,
        case.context,
        confirmation_selector="#received",
        confirmation_text="Fictional application received",
    )


def test_suggest_approved_contact_and_verified_pdf_only(example):
    resume = example.descriptor.fields[-1]
    resume.label = "Upload your résumé (PDF)"
    resume.required = False
    example.descriptor.fields.append(
        FormField(key="letter", type="file", label="Cover letter", selector="#letter")
    )
    mapping, missing = suggest(example)
    assert missing == []
    assert "fictional@example.invalid" not in json.dumps(mapping)
    fields = mapping["steps"][0]["fields"]
    assert fields["letter"] == fields["portfolio"] == {"kind": "blank"}
    assert fields["resume"]["sha256"] == example.manifest["artifacts"]["resume.pdf"]
    planned = build(example, mapping=mapping)
    assert planned["values"][0] == {
        "name": "Fictional Candidate",
        "email": "fictional@example.invalid",
        "phone": "12025550123",
        "resume": str(Path(example.export_dir) / "resume.pdf"),
        "portfolio": None,
        "letter": None,
    }
    assert planned["plan"].steps[0].action_selector == "#submit"


def test_no_inferred_consent_answers_or_success_rules(example):
    example.descriptor.fields.extend(
        [
            FormField(
                key="consent", type="checkbox", label="Consent", selector="#a", required=True
            ),
            FormField(
                key="reference", type="email", label="Manager email", selector="#b", required=True
            ),
            FormField(
                key="secret", type="password", label="Password", selector="#c", required=True
            ),
            FormField(key="gender", type="text", label="Gender", selector="#d"),
        ]
    )
    example.descriptor.actions.append(FormAction(label="Apply now", selector="#also"))
    mapping, missing = suggest_mapping(
        example.descriptor, example.context, confirmation_selector="#thanks", confirmation_text=" "
    )
    assert missing == ["consent", "reference", "secret", "action_selector", "wait.confirmation"]
    step = mapping["steps"][0]
    assert step["fields"]["gender"] == {"kind": "blank"}
    assert all(step["fields"][key] is None for key in ("consent", "reference", "secret"))
    assert step["action_selector"] is None
    assert step["wait"]["confirmation"] == {"selector": "#thanks", "text_contains": None}
    with pytest.raises(ValueError):
        build(example, mapping=mapping)


def test_ambiguous_or_excluded_contacts_stay_unmapped(example):
    context = example.context
    context["profile"].facts.append(
        Fact(id="alt", category="contact", text="other@example.invalid", approved=True)
    )
    context["package"]["selected_fact_ids"].append("alt")
    assert suggest(example)[1] == ["email"]
    context["profile"].facts[-1].approved = False
    assert not suggest(example)[1]
    context["package"]["selected_fact_ids"].remove("contact")
    assert suggest(example)[1] == ["email", "phone"]


def test_duplicate_purposes_and_split_name_require_review(example):
    example.descriptor.fields.append(
        FormField(
            key="another", type="email", label="Email address*", selector="#other", required=True
        )
    )
    example.descriptor.fields[2].label = "First name"
    example.descriptor.actions[0].label = "Save draft"
    assert suggest(example)[1] == ["email", "name", "another", "action_selector"]
    example.descriptor.fields[-1].key = "email"
    with pytest.raises(ValueError, match="distinct keys"):
        suggest(example)
    example.descriptor.form_count = 2
    with pytest.raises(ValueError, match="single application"):
        suggest(example)


def test_different_requisition_requires_explicit_review(example):
    example.descriptor.url = "https://example.org/other-application"
    mapping, missing = suggest(example)
    assert missing == ["origin_note"]
    assert mapping["origin_note"] == ""
    with pytest.raises(ValueError, match="origin_note"):
        build(example, mapping=mapping)
