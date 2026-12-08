"""Host-profile validation rules (no browser, no network)."""

from tools.validate_host_profiles import validate


def profile(**overrides):
    base = {
        "host": "example",
        "match": {"url_contains": "example.com"},
        "open_apply": ["I'm interested"],
        "submit_texts": ["Submit Application"],
        "field_overrides": [{"label_regex": "current location", "value_from": "location"}],
    }
    base.update(overrides)
    return base


def test_valid_profile_passes(tmp_path):
    path = tmp_path / "example.json"
    assert validate(profile(), path) == []


def test_unknown_value_source_is_rejected(tmp_path):
    path = tmp_path / "example.json"
    problems = validate(
        profile(field_overrides=[{"label_regex": "x", "value_from": "invented_value"}]), path
    )
    assert any("not a consented value key" in problem for problem in problems)


def test_bypass_instructions_are_rejected(tmp_path):
    path = tmp_path / "example.json"
    problems = validate(profile(notes="how to bypass the captcha"), path)
    assert any("forbidden instruction" in problem for problem in problems)


def test_missing_match_is_rejected(tmp_path):
    path = tmp_path / "example.json"
    problems = validate(profile(match={}), path)
    assert any("match.url_contains" in problem for problem in problems)
