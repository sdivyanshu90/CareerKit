"""Regression cases from the provider and network audit; all responses are fictional."""

import json
import socket
from types import SimpleNamespace

import pytest

from careerkit import jobs, security
from careerkit.models import Job
from careerkit.security import FetchError, Response


def test_html_requirements_preserve_inline_words_and_list_structure():
    job = jobs.parse_job("""<h1>Software <span>Engineer</span></h1>
<h2>Requirements</h2><ul><li>Python</li><li>SQL</li></ul>
<h2>Preferred skills</h2><ul><li>Docker</li></ul>
<p>Build <strong>reliable</strong> services.</p>""")
    assert job.title == "Software Engineer"
    assert job.required == ["Python", "SQL"]
    assert job.preferred == ["Docker"]
    assert "Build reliable services." in job.description


def test_greenhouse_alias_urls_deduplicate():
    first = Job(
        title="Engineer",
        description="Fictional",
        source_url="https://boards.greenhouse.io/example/jobs/123?gh_src=abc",
    )
    second = first.model_copy(
        update={"source_url": "https://job-boards.greenhouse.io/example/jobs/123#apply"}
    )
    assert jobs.fingerprint(first) == jobs.fingerprint(second)


def test_generic_meaningful_query_identifiers_are_not_discarded():
    first = Job(
        title="Engineer", description="Fictional", source_url="https://example.org/job?ref=123"
    )
    second = first.model_copy(update={"source_url": "https://example.org/job?ref=456"})
    assert jobs.fingerprint(first) != jobs.fingerprint(second)
    assert jobs.canonical_url("https://example.org/job?open=") != jobs.canonical_url(
        "https://example.org/job"
    )


def test_import_scopes_two_anchored_roles_to_the_requested_section(monkeypatch):
    page = "https://fiction.invalid/careers"
    markup = """<h1>Careers at Fiction</h1>
        <section id="quality"><h2>QA Engineer</h2><h3>Required</h3><ul><li>Testing</li></ul></section>
        <h2 id="backend">Backend Developer</h2><h3>Required</h3><ul><li>Python</li></ul>
        <h2 id="sales">Sales Manager</h2><h3>Required</h3><ul><li>Sales</li></ul>"""
    monkeypatch.setattr(jobs, "safe_fetch", lambda url, **kw: Response(page, markup, "text/html"))
    quality, backend = (jobs.import_url(page + "#" + role) for role in ("quality", "backend"))
    assert (quality.title, quality.required) == ("QA Engineer", ["Testing"])
    assert (backend.title, backend.required) == ("Backend Developer", ["Python"])
    assert quality.source_url == page + "#quality" and backend.source_url == page + "#backend"
    assert "Sales" not in backend.description
    assert jobs.fingerprint(quality) != jobs.fingerprint(backend)
    with pytest.raises(FetchError, match="role section"):
        jobs.import_url(page + "#nonexistent")


def test_greenhouse_null_optional_fields_and_inline_title(monkeypatch):
    raw = {
        "id": 1,
        "title": "Senior <span>Engineer</span>",
        "location": None,
        "content": "<h2>Required</h2><ul><li>Python</li></ul>",
        "pay_input_ranges": None,
    }
    monkeypatch.setattr(
        jobs,
        "safe_fetch",
        lambda url, **kwargs: Response(url, json.dumps({"jobs": [raw]}), "application/json"),
    )
    monkeypatch.setattr(jobs, "BOARD_RATE_GATE", security.RateGate(min_seconds=0))
    job = jobs.GreenhouseProvider().search("example")[0]
    assert job.title == "Senior Engineer"
    assert job.required == ["Python"]
    assert job.salary_max is None and job.location is None


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        "text",
        {"content": None, "title": "Engineer"},
        {"content": "Text", "title": None},
        {"content": "Text", "title": "Engineer", "location": "Remote"},
    ],
)
def test_malformed_provider_records_fail_with_manual_fallback(monkeypatch, raw):
    monkeypatch.setattr(
        jobs,
        "safe_fetch",
        lambda url, **kwargs: Response(url, json.dumps({"jobs": [raw]}), "application/json"),
    )
    monkeypatch.setattr(jobs, "BOARD_RATE_GATE", security.RateGate(min_seconds=0))
    with pytest.raises(FetchError, match="manual import"):
        jobs.GreenhouseProvider().search("example")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"remote": "remtoe"},
        {"salary_min": float("nan"), "currency": "USD"},
        {"salary_min": float("inf"), "currency": "USD"},
        {"salary_min": -1, "currency": "USD"},
        {"salary_min": 100},
    ],
)
def test_invalid_filters_do_not_silently_return_empty_results(kwargs):
    with pytest.raises(ValueError):
        jobs.filter_jobs([], **kwargs)


def test_rate_limit_is_not_retried(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))],
    )
    calls = []
    monkeypatch.setattr(
        security,
        "_request",
        lambda target: calls.append(target) or (429, {"retry-after": "3600"}, b""),
    )
    with pytest.raises(FetchError, match="429"):
        security.safe_fetch("https://example.org/job")
    assert len(calls) == 1


def test_zero_robots_rate_fails_closed(monkeypatch):
    monkeypatch.setattr(
        security,
        "safe_fetch",
        lambda url, **kwargs: Response(url, "User-agent: *\nAllow: /", "text/plain"),
    )
    monkeypatch.setattr(
        security.RobotFileParser, "request_rate", lambda *a: SimpleNamespace(requests=0, seconds=1)
    )
    with pytest.raises(FetchError, match="rate"):
        security._robots_allowed("https://example.org/job")


# --- G11/G12: second provider and rate policy ----------------------------------


def test_lever_provider_normalizes_public_postings(monkeypatch):
    raw = {
        "id": "fictional-lever-id",
        "text": "Senior Engineer",
        "descriptionPlain": "<h2>Requirements</h2><ul><li>Python</li><li>SQL</li></ul>",
        "hostedUrl": "https://jobs.lever.co/fictional/fictional-lever-id",
        "categories": {"location": "Bengaluru, India"},
    }
    monkeypatch.setattr(
        jobs, "safe_fetch", lambda url, **k: Response(url, json.dumps([raw]), "application/json")
    )
    monkeypatch.setattr(jobs, "BOARD_RATE_GATE", security.RateGate(min_seconds=0))
    result = jobs.LeverProvider().search("fictional")
    assert result[0].title == "Senior Engineer"
    assert result[0].required == ["Python", "SQL"]
    assert result[0].source.startswith("lever")
    assert result[0].source_url == raw["hostedUrl"]
    assert result[0].location == "Bengaluru, India"


def test_lever_provider_malformed_payloads_fail_with_manual_fallback(monkeypatch):
    monkeypatch.setattr(
        jobs,
        "safe_fetch",
        lambda url, **k: Response(url, json.dumps({"shape": "wrong"}), "application/json"),
    )
    monkeypatch.setattr(jobs, "BOARD_RATE_GATE", security.RateGate(min_seconds=0))
    with pytest.raises(FetchError, match="manual import"):
        jobs.LeverProvider().search("fictional")


def test_rate_limit_surfaces_provider_retry_after_without_auto_retry(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))],
    )
    monkeypatch.setattr(security, "_request", lambda target: (429, {"Retry-After": "7"}, b""))
    with pytest.raises(FetchError, match="Retry-After 7"):
        security.safe_fetch("https://example.org/jobs/1")


def test_rate_gate_enforces_minimum_interval():
    calls = []

    class Clock:
        def __init__(self):
            self.now = 0.0

    clock = Clock()

    def monotonic():
        return clock.now

    def sleep(seconds):
        clock.now += seconds
        calls.append(seconds)

    gate = security.RateGate(min_seconds=1.0)
    gate.wait(clock=monotonic, sleep=sleep)
    gate.wait(clock=monotonic, sleep=sleep)
    gate.wait(clock=monotonic, sleep=sleep)
    # The first call proceeds; each later call sleeps out the interval once.
    assert calls == [1.0, 1.0]
    assert clock.now >= 2.0


# --- N22: declared charsets are parsed as standard MIME parameters ------------


def test_quoted_charset_is_honored_and_decoding_fails_closed():
    headers = {"content-type": 'text/html; charset="ISO-8859-1"'}
    text = security._decoded_text(headers, "Café rôle, année".encode("ISO-8859-1"))
    assert text == "Café rôle, année"
    # Unquoted aliases stay valid; a missing parameter defaults to UTF-8.
    assert (
        security._decoded_text(
            {"content-type": "text/html; charset=latin1"}, "café".encode("latin-1")
        )
        == "café"
    )
    assert security._decoded_text({}, "café".encode()) == "café"
    # Unsupported charset names and strict decode failures fail closed.
    with pytest.raises(FetchError, match="Unsupported charset"):
        security._decoded_text({"content-type": "text/html; charset=krash-jis"}, b"abc")
    with pytest.raises(FetchError, match="Cannot decode"):
        security._decoded_text({"content-type": "text/html; charset=utf-8"}, b"caf\xff\xe9")


def test_public_fetch_preserves_rate_budget_only(monkeypatch):
    import careerkit.security as security

    monkeypatch.setattr(
        security, "validate_url", lambda url: security.Target(url, "fixture.test", "8.8.8.8", "/")
    )
    monkeypatch.setattr(
        security,
        "_request",
        lambda _: (
            200,
            {
                "content-type": "application/json",
                "x-ratelimit-remaining": "1",
                "x-ratelimit-reset": "7",
                "set-cookie": "fictional",
            },
            b"{}",
        ),
    )
    found = security.safe_fetch("https://fixture.test/jobs")
    assert found.headers == {"x-ratelimit-remaining": "1", "x-ratelimit-reset": "7"}
