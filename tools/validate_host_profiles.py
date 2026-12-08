"""Validate the host-profile files the assisted-application engine merges.

Each profile describes site facts only. This checker keeps them honest: a profile
may name controls and map a label to a consented value key, but it may never
carry a value, a credential or a bypass instruction.
"""

import json
from pathlib import Path

PROFILE_DIR = Path(__file__).with_name("host_profiles")
ALLOWED_VALUE_KEYS = {
    "email",
    "phone",
    "first_name",
    "last_name",
    "linkedin",
    "location",
    "current_title",
    "office_answer",
    "experience_answer",
    "notice_period",
    "work_authorization",
    "current_ctc_lpa",
    "expected_ctc_lpa",
    "current_ctc_inr",
    "expected_ctc_inr",
    "current_ctc_band",
    "expected_ctc_band",
}
BANNED_KEYWORDS = ("bypass", "solve captcha", "recaptcha token", "cookie secret")


def validate(profile: dict, path: Path) -> list[str]:
    problems = []
    if not profile.get("host"):
        problems.append(f"{path.name}: missing host")
    match = profile.get("match") or {}
    if not match.get("url_contains"):
        problems.append(f"{path.name}: missing match.url_contains")
    for key in ("open_apply", "submit_texts"):
        value = profile.get(key)
        if value is not None and not isinstance(value, list):
            problems.append(f"{path.name}: {key} must be a list of visible control texts")
    for override in profile.get("field_overrides") or []:
        if not override.get("label_regex") or not override.get("value_from"):
            problems.append(f"{path.name}: field_override needs label_regex and value_from")
            continue
        if override["value_from"] not in ALLOWED_VALUE_KEYS:
            problems.append(
                f"{path.name}: value_from '{override['value_from']}' is not a consented value key"
            )
    blob = json.dumps(profile).casefold()
    for keyword in BANNED_KEYWORDS:
        if keyword in blob:
            problems.append(f"{path.name}: contains forbidden instruction '{keyword}'")
    return problems


def main() -> int:
    if not PROFILE_DIR.is_dir():
        print("no host_profiles directory")
        return 0
    problems = []
    count = 0
    for path in sorted(PROFILE_DIR.glob("*.json")):
        count += 1
        try:
            profile = json.loads(path.read_text())
        except Exception as exc:
            problems.append(f"{path.name}: invalid JSON ({exc})")
            continue
        problems.extend(validate(profile, path))
    for problem in problems:
        print(problem)
    print(f"profiles checked: {count} | problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
