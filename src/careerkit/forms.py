"""Form-field matching for assisted application filling.

Pure logic only: no browser, no network. Every answer comes from the
candidate's own consented values; anything unknown is reported as unknown
rather than guessed.
"""

import re

EMAIL_RE = re.compile(r"e-?mail", re.I)
PHONE_RE = re.compile(r"phone|tel\b|mobile|contact number", re.I)
FIRST_RE = re.compile(r"first.?name|given name", re.I)
LAST_RE = re.compile(r"last.?name|surname|family name", re.I)
FULL_RE = re.compile(r"full.?name|^name$|your name", re.I)
LINKEDIN_RE = re.compile(r"linkedin", re.I)
COVER_RE = re.compile(
    r"cover letter|why (do you want|are you|would you)|tell us about|motivation",
    re.I,
)
OFFICE_Q_RE = re.compile(r"on.?site|work from (?:the )?office|relocat|in.?office", re.I)
EXPERIENCE_Q_RE = re.compile(
    r"years? of (experience|industry|software)|total experience|non.?internship|work experience",
    re.I,
)
NOTICE_Q_RE = re.compile(r"notice period|when can you join|date of joining|available to join", re.I)
AUTHORIZATION_Q_RE = re.compile(
    r"work authori|authoris|visa status|legally (able|authorised|authorized)|citizen",
    re.I,
)
SALARY_WORD_RE = re.compile(r"ctc|salary|compensation|pay", re.I)


def is_notice_or_authorization(label: str) -> bool:
    """Fields only the candidate can answer (notice period, work authorization)."""
    return bool(NOTICE_Q_RE.search(label) or AUTHORIZATION_Q_RE.search(label))


def is_expected_label(label: str) -> bool:
    """Detect the expected-salary field even when the employer misspells it."""
    lowered = label.casefold()
    if "expected" in lowered:
        return True
    # Common misspellings in real postings: "Exepected", "Expectd", "Expected CTC".
    # Field labels carry ids and names before the visible wording, so the
    # pattern is matched anywhere in the label rather than on its first token.
    return bool(re.search(r"\bex\w*pect", lowered))


def is_current_label(label: str) -> bool:
    lowered = label.casefold()
    if is_expected_label(label):
        return False
    return "current" in lowered or "present" in lowered


def is_salary_label(label: str, expected: bool | None = None) -> bool:
    lowered = label.casefold()
    if expected is True and not is_expected_label(label):
        return False
    if expected is False and not is_current_label(label):
        return False
    return bool(SALARY_WORD_RE.search(lowered))


def salary_answer(values: dict, label: str, expected: bool) -> str | None:
    """Salary answer in the unit the form asks for: LPA, band, or rupees."""
    lowered = label.casefold()
    lpa = values.get("expected_ctc_lpa" if expected else "current_ctc_lpa")
    rupees = values.get("expected_ctc_inr" if expected else "current_ctc_inr")
    band = values.get("expected_ctc_band" if expected else "current_ctc_band")
    if "lpa" in lowered and lpa:
        return str(lpa)
    if band and any(word in lowered for word in ("band", "range")):
        return str(band)
    if rupees:
        return str(rupees)
    return None


def band_option_match(options: list[str], band: str, lpa) -> str | None:
    """Pick the dropdown option whose band contains the candidate's figure."""
    if not band or lpa is None:
        return None
    parts = band.split("-")
    try:
        band_low, band_high = float(parts[0]), float(parts[-1])
    except ValueError:
        return None
    exact = None
    for option in options:
        text = option.strip()
        numbers = [float(number) for number in re.findall(r"\d+(?:\.\d+)?", text)]
        if len(numbers) < 2:
            if len(numbers) == 1 and numbers[0] == float(lpa) and exact is None:
                exact = text
            continue
        option_low, option_high = numbers[0], numbers[1]
        if not (option_low <= float(lpa) <= option_high):
            continue
        # The option must also be consistent with the band the candidate stated.
        if option_high < band_low or option_low > band_high:
            continue
        return text
    return exact


CONSENT_RE = re.compile(r"terms|privacy policy|consent to", re.I)


def is_consent_label(label: str) -> bool:
    """Standard consent wording (not a factual certification)."""
    if re.search(r"certif|attest|declare|true and correct", label, re.I):
        return False
    return bool(CONSENT_RE.search(label))


def answer_for(label: str, values: dict, cover_letter: str = "") -> tuple[str | None, str]:
    """Return (answer, kind) for a field label, or (None, reason) when unknown.

    Notice period and work authorization are answered only from values the
    candidate supplied; until they do, the field stops the application.
    """
    if is_notice_or_authorization(label):
        key = "notice_period" if NOTICE_Q_RE.search(label) else "work_authorization"
        supplied = str(values.get(key) or "").strip()
        if supplied:
            return supplied, "candidate-provided"
        return None, "candidate-only"
    if EXPERIENCE_Q_RE.search(label) and values.get("experience_answer"):
        return values["experience_answer"], "experience"
    if is_salary_label(label):
        expected = is_expected_label(label)
        answer = salary_answer(values, label, expected)
        if answer:
            return answer, "salary"
        return None, "unknown-salary"
    if OFFICE_Q_RE.search(label) and values.get("office_answer"):
        return values["office_answer"], "office"
    if EMAIL_RE.search(label):
        return values.get("email"), "email"
    if PHONE_RE.search(label):
        return values.get("phone"), "phone"
    if FIRST_RE.search(label):
        return values.get("first_name"), "first-name"
    if LAST_RE.search(label):
        return values.get("last_name"), "last-name"
    if FULL_RE.search(label):
        full = f"{values.get('first_name', '')} {values.get('last_name', '')}".strip()
        return (full or None), "full-name"
    if LINKEDIN_RE.search(label):
        return values.get("linkedin"), "linkedin"
    if COVER_RE.search(label):
        return (cover_letter or None), "cover-letter"
    return None, "unmatched"
