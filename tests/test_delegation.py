"""Fictional employer scope checks only. No portal or network activity."""

import json
import os
from datetime import UTC, datetime, timedelta

import pytest

from careerkit.delegation import Rule, install, load, revoke
from careerkit.models import Job, Profile
from careerkit.storage import Store

PREFIX = "https://jobs.ashbyhq.com/Fictional"


@pytest.fixture
def example(tmp_path):
    store = Store(tmp_path / "private")
    store.save_profile(Profile(name="Fictional Candidate"))
    data = {
        "expires_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        "max_attempts": 2,
        "rules": [
            {
                "company": "Fictional Team",
                "titles": ["Software Engineer"],
                "locations": ["Remote (Worldwide)"],
                "url_prefix": "https://JOBS.ASHBYHQ.COM:443/Fictional/",
                "confirmation_selector": "#confirmation",
                "confirmation_text": "Fictional application received",
            }
        ],
    }
    job = Job(
        title=" Software  Engineer ",
        company="FICTIONAL TEAM",
        location="remote (Worldwide)",
        source_url=PREFIX + "/posting",
        apply_url=PREFIX + "/posting/application",
        description="Fictional posting",
    )
    path = tmp_path / "authored.json"
    path.write_text(json.dumps(data))
    return store, data, job, path


def test_install_match_restart_revoke(example):
    store, _, job, path = example
    with pytest.raises(ValueError, match="No campaign permit"):
        load(store)
    permit = install(store, path)
    assert permit.rules[0].url_prefix == PREFIX
    stored = load(Store(store.root))
    assert stored.digest() == permit.digest()
    assert stored.match(store.profile(), job, 70) == permit.rules[0]
    job.apply_url = None
    assert stored.match(store.profile(), job, 100) == permit.rules[0]
    if os.name != "nt":
        assert (store.root / "delegation.json").stat().st_mode & 0o077 == 0
    revoke(store)
    revoke(store)
    with pytest.raises(ValueError, match="No campaign permit"):
        load(store)


@pytest.mark.parametrize(
    "prefix",
    [
        "http://jobs.ashbyhq.com/Fictional",
        "https://jobs.ashbyhq.com",
        "https://jobs.ashbyhq.com/",
        "https://jobs.ashbyhq.com/*",
        "https://boards.greenhouse.io/embed/job_app",
        "https://user@jobs.ashbyhq.com/Fictional",
        "https://jobs.ashbyhq.com:8443/Fictional",
        "https://127.0.0.1/Fictional",
        "https://[::1]/Fictional",
        "https://host.local/Fictional",
        PREFIX + "/../other",
        PREFIX + "/%252e%252e/other",
        PREFIX + "/%2fother",
        PREFIX + "/x\\other",
        PREFIX + "?next=other",
        PREFIX + "#apply",
    ],
)
def test_invalid_prefix(example, prefix):
    _, data, _, _ = example
    with pytest.raises(ValueError):
        Rule(**{**data["rules"][0], "url_prefix": prefix})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("company", "Fictional Team Holdings"),
        ("title", "Senior Software Engineer"),
        ("location", "Remote"),
        ("location", None),
        ("apply_url", PREFIX + "Other/posting"),
        ("apply_url", PREFIX.lower() + "/posting"),
        ("apply_url", "https://jobs.ashbyhq.com.evil.example/Fictional/posting"),
        ("apply_url", PREFIX + "/%2E%2E/other"),
        ("apply_url", PREFIX + "/posting?redirect=other"),
    ],
)
def test_near_matches_and_external_apply_urls_do_not_fall_back_to_source(example, field, value):
    store, _, job, path = example
    setattr(job, field, value)
    with pytest.raises(ValueError):
        install(store, path).match(store.profile(), job, 99)


def test_ambiguous_rules_and_ineligible_scores(example):
    store, data, job, path = example
    permit = install(store, path)
    for score in [69.99, float("nan"), 101, True]:
        with pytest.raises(ValueError, match="Score"):
            permit.match(store.profile(), job, score)
    data["rules"] *= 2
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="exactly one"):
        install(store, path).match(store.profile(), job, 90)


def test_expiry_and_profile_are_checked_at_use(example):
    store, _, job, path = example
    permit = install(store, path)
    permit.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    with pytest.raises(ValueError, match="expired"):
        permit.match(store.profile(), job, 90)
    permit = load(store)
    profile = store.save_profile(Profile(name="Fictional Updated Profile"))
    with pytest.raises(ValueError, match="Profile changed"):
        permit.match(profile, job, 90)
    with pytest.raises(ValueError, match="Profile changed"):
        load(store)
    revoke(store)


@pytest.mark.parametrize(
    "changes",
    [
        {"expires_at": "2099-12-01T10:00:00"},
        {"expires_at": "2099999999"},
        {"expires_at": "2000-01-01T10:00:00Z"},
        {"max_attempts": 0},
        {"max_attempts": True},
        {"min_score": "70"},
        {"profile_sha256": "0" * 64},
        {"unrecognized": "value"},
        {"rules": []},
    ],
)
def test_invalid_replacement_preserves_installed_scope(example, changes):
    store, data, _, path = example
    installed = install(store, path)
    path.write_text(json.dumps({**data, **changes}))
    with pytest.raises(ValueError):
        install(store, path)
    assert load(store).digest() == installed.digest()


def test_symlinks_are_refused_including_on_revoke(example):
    store, _, _, path = example
    destination = store.root / "delegation.json"
    try:
        destination.symlink_to(path)
    except OSError:
        pytest.skip("This platform requires privileges to create symlinks")
    for operation in (
        lambda: install(store, destination),
        lambda: install(store, path),
        lambda: load(store),
        lambda: revoke(store),
    ):
        with pytest.raises(ValueError, match="symlink"):
            operation()
    assert path.is_file() and destination.is_symlink()


def test_duplicate_scope_keys_are_ambiguous(example):
    store, _, _, path = example
    path.write_text('{"max_attempts":1,' + path.read_text()[1:])
    with pytest.raises(ValueError, match="Duplicate"):
        install(store, path)
