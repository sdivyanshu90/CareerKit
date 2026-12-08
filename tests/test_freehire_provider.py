"""Freehire catalogue provider regressions (public API contract, mocked reads)."""

import json

import pytest

from careerkit import jobs, security
from careerkit.security import FetchError, Response

FACETS = {
    "data": {
        "facets": {
            "countries": {"in": 1200, "us": 900},
            "seniority": {"junior": 10, "middle": 5, "senior": 90},
            "work_mode": {"remote": 4, "onsite": 9, "hybrid": 3},
            "skills": {"python": 500, "go": 200},
        }
    }
}

POSTING = {
    "public_slug": "backend-engineer-fictional-labs",
    "source": "fictional-board",
    "external_id": "fictional-1",
    "url": "https://example.org/jobs/backend-engineer",
    "title": "Backend Engineer",
    "company": "Fictional Labs",
    "location": "Bengaluru, India",
    "description": "<p>Build Python services</p><ul><li>Python</li><li>SQL</li></ul>",
    "countries": ["in"],
    "skills": ["python", "sql"],
    "enrichment": {
        "seniority": "junior",
        "experience_years_min": 1,
        "requirements": [
            {"text": "1+ years of Python experience", "priority": "required"},
            {"text": "SQL", "priority": "preferred"},
        ],
    },
    "reality": {"class": "fresh", "repost_count": 5, "mass_posting_count": 3},
}


def fake_fetch(monkeypatch, payloads: dict, headers: dict | None = None):
    def _fetch(url: str, **kwargs):
        for fragment, payload in payloads.items():
            if fragment in url:
                return Response(url, json.dumps(payload), "application/json", headers or {})
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(jobs, "safe_fetch", _fetch)
    monkeypatch.setattr(jobs, "BOARD_RATE_GATE", security.RateGate(min_seconds=0))


def test_freehire_provider_normalizes_postings(monkeypatch):
    fake_fetch(
        monkeypatch,
        {
            "/jobs/facets": FACETS,
            "/agent/jobs/search": {"data": [POSTING], "meta": {"ignored_params": []}},
        },
    )
    results = jobs.FreehireProvider().search(
        "python", countries=["IN"], seniority=["junior"], work_mode=["remote"], limit=5
    )
    assert len(results) == 1
    job = results[0]
    assert job.title == "Backend Engineer"
    assert job.company == "Fictional Labs"
    assert job.location == "Bengaluru, India"
    assert job.source_url == "https://example.org/jobs/backend-engineer"
    assert job.source.startswith("freehire:")
    # Enrichment requirements win over re-parsed text.
    assert "1+ years of Python experience" in job.required
    assert "SQL" in job.preferred
    # A single appearance is normal; only repeated mass postings are flagged.
    assert not any("mass posting" in warning for warning in job.warnings)
    assert any("minimum experience" in warning for warning in job.warnings)
    assert any("reposted" in warning for warning in job.warnings)


def test_freehire_provider_refuses_ignored_filters(monkeypatch):
    fake_fetch(
        monkeypatch,
        {
            "/jobs/facets": FACETS,
            "/agent/jobs/search": {"data": [], "meta": {"ignored_params": [{"param": "country"}]}},
        },
    )
    with pytest.raises(FetchError, match="ignored filter"):
        jobs.FreehireProvider().search("python", countries=["in"])


def test_freehire_provider_rejects_non_canonical_filter_values(monkeypatch):
    fake_fetch(monkeypatch, {"/jobs/facets": FACETS})
    with pytest.raises(ValueError, match="canonical"):
        jobs.FreehireProvider().search("python", seniority=["principal-engineer"])


def test_freehire_provider_refuses_when_rate_budget_is_low(monkeypatch):
    fake_fetch(
        monkeypatch,
        {
            "/jobs/facets": FACETS,
            "/agent/jobs/search": {"data": [], "meta": {}},
        },
        headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "42"},
    )
    with pytest.raises(FetchError, match="rate budget"):
        jobs.FreehireProvider().search("python")


def test_freehire_provider_validates_limit(monkeypatch):
    fake_fetch(monkeypatch, {"/jobs/facets": FACETS})
    with pytest.raises(ValueError, match="limit"):
        jobs.FreehireProvider().search("python", limit=0)


def test_freehire_provider_drops_malformed_catalogue_rows(monkeypatch):
    blob = {
        "public_slug": "malformed",
        "title": "Backend Engineer",
        "company": "Policybazaar Job Title: " + "x" * 600,
        "description": "<p>Backend</p>",
        "url": "https://example.org/jobs/malformed",
        "enrichment": {},
    }
    mojibake = {
        "public_slug": "mojibake",
        "title": "AI Engineer â Education",
        "company": "Fictional Labs",
        "description": "<p>Python</p>",
        "url": "https://example.org/jobs/mojibake",
        "enrichment": {},
    }
    fake_fetch(
        monkeypatch,
        {
            "/jobs/facets": FACETS,
            "/agent/jobs/search": {"data": [blob, mojibake], "meta": {}},
        },
    )
    results = jobs.FreehireProvider().search("python")
    # The malformed company blob is dropped; the mojibake title is repaired.
    assert [job.title for job in results] == ["AI Engineer – Education"]


def test_freehire_plain_text_preserves_required_and_preferred_sections(monkeypatch):
    posting = dict(
        POSTING, enrichment={}, description="Requirements:\n- Python\n- SQL\nPreferred:\n- Go"
    )
    fake_fetch(monkeypatch, {"/jobs/facets": FACETS, "/agent/jobs/search": {"data": [posting]}})
    job = jobs.FreehireProvider().search("engineer")[0]
    assert job.required == ["Python", "SQL"] and job.preferred == ["Go"]


def test_public_catalogue_keeps_source_and_apply_destination_separate(monkeypatch):
    slug = POSTING["public_slug"]
    catalogue = f"https://freehire.me/jobs/{slug}"
    redirect = f"https://freehire.me/api/v1/go/{slug}?src=web"
    rows = [
        dict(POSTING, url="", apply_url=redirect),
        dict(POSTING, url="", apply_url=redirect.removeprefix("https://freehire.me")),
        dict(POSTING, url="", direct_apply=True),
        dict(POSTING, source_url="https://example.org/original", apply_url=redirect),
        dict(POSTING, url="", apply_url="https://private.invalid/pretend"),
        dict(POSTING, url="", apply_url="/api/v1/go/a-different-role"),
        dict(POSTING, url="https://user:password@example.org/x"),
        dict(POSTING, url="https://127.0.0.1/x"),
        dict(POSTING, url="file:///example", public_slug="//other.example/x"),
    ]
    fake_fetch(monkeypatch, {"/jobs/facets": FACETS, "/agent/jobs/search": {"data": rows}})
    results = jobs.FreehireProvider().search("developer")
    assert any("Verify the employer" in w for w in results[0].warnings)
    assert not any("Verify the employer" in w for w in results[2].warnings)
    assert [(r.source_url, r.apply_url) for r in results] == [
        (catalogue, redirect),
        (catalogue, redirect),
        (catalogue, catalogue),
        ("https://example.org/original", POSTING["url"]),
        (catalogue, None),
        (catalogue, None),
        (catalogue, None),
        (catalogue, None),
    ]


def test_legacy_freehire_slug_recovers_without_duplicate_or_lost_history(tmp_path):
    import hashlib

    from careerkit.models import Job, Status
    from careerkit.storage import Store

    store = Store(tmp_path / "state")
    slug = POSTING["public_slug"]
    # Insert the precise legacy serialized representation and old fingerprint.
    old = Job(title="Backend Engineer", description="Fictional role", source="freehire:example")
    snapshot = {**old.model_dump(), "source_url": slug}
    with store.connect() as db:
        db.execute(
            "INSERT INTO jobs VALUES (?,?,?)",
            (old.id, hashlib.sha256(slug.encode()).hexdigest(), json.dumps(snapshot)),
        )
        db.execute("INSERT INTO applications(job_id,status) VALUES (?,?)", (old.id, Status.applied))
        db.execute(
            "INSERT INTO job_revisions VALUES (?,?,?,?,?)",
            (old.id, 1, json.dumps(snapshot), old.retrieved_at, "Original"),
        )
    source_url = "https://freehire.me/jobs/" + slug
    assert store.job(old.id).source_url == store.jobs()[0].source_url == source_url
    assert store.applications()[0]["data"]["source_url"] == source_url
    fresh = jobs._freehire_job(dict(POSTING, url="", apply_url="/api/v1/go/" + slug))
    saved, created = store.save_job(fresh)
    assert not created and saved.id == old.id and len(store.jobs()) == 1
    assert store.applications()[0]["status"] == "applied"
    assert store.job_history(old.id)[0]["job"]["source_url"] == slug
