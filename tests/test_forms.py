"""Field-matching logic for assisted application filling (no browser needed)."""

from careerkit.forms import (
    answer_for,
    band_option_match,
    is_notice_or_authorization,
    is_salary_label,
    salary_answer,
)

VALUES = {
    "first_name": "Test",
    "last_name": "Candidate",
    "email": "candidate@example.invalid",
    "phone": "+919999999999",
    "linkedin": "https://www.linkedin.com/in/test/",
    "current_ctc_lpa": 14,
    "expected_ctc_lpa": 17,
    "current_ctc_inr": 1400000,
    "expected_ctc_inr": 1700000,
    "current_ctc_band": "12-15",
    "expected_ctc_band": "16-18",
    "office_answer": "Hybrid only",
    "experience_answer": "4 years",
}


def test_contact_and_name_fields_map_to_consented_values():
    assert answer_for("Email", VALUES)[0] == VALUES["email"]
    assert answer_for("Mobile number", VALUES)[0] == VALUES["phone"]
    assert answer_for("First Name", VALUES)[0] == "Test"
    assert answer_for("Last Name", VALUES)[0] == "Candidate"
    assert answer_for("Full Name", VALUES)[0] == "Test Candidate"
    assert answer_for("LinkedIn profile", VALUES)[0] == VALUES["linkedin"]


def test_salary_answers_follow_the_forms_own_unit():
    assert salary_answer(VALUES, "Current CTC (in LPA)", expected=False) == "14"
    assert salary_answer(VALUES, "Current CTC", expected=False) == "1400000"
    assert salary_answer(VALUES, "Expected CTC (in LPA)", expected=True) == "17"
    assert salary_answer(VALUES, "Expected CTC", expected=True) == "1700000"
    assert is_salary_label("Current -  CTC", expected=False)
    assert is_salary_label("Expected salary", expected=True)
    assert not is_salary_label("Current -  CTC", expected=True)


def test_band_option_matching_picks_the_containing_band():
    options = ["-None-", "12-15 LPA", "16-18 LPA", "19-22 LPA"]
    assert band_option_match(options, "12-15", 14) == "12-15 LPA"
    assert band_option_match(options, "16-18", 17) == "16-18 LPA"
    assert band_option_match(options, "24-30", 27) is None


def test_candidate_only_fields_are_never_guessed():
    assert is_notice_or_authorization("Notice period")
    assert is_notice_or_authorization("Are you legally authorized to work")
    assert answer_for("Notice period", VALUES) == (None, "candidate-only")
    assert answer_for("Work authorization", VALUES) == (None, "candidate-only")


def test_experience_and_office_use_the_candidate_answers():
    assert answer_for("Total experience", VALUES)[0] == "4 years"
    assert answer_for("Are you open to on-site work?", VALUES)[0] == VALUES["office_answer"]


def test_unknown_fields_return_no_answer():
    assert answer_for("How did you hear about us?", VALUES) == (None, "unmatched")
