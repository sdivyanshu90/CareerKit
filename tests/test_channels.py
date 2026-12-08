"""Public channel discovery tests use fictional publisher HTML and no network."""

import pytest

from careerkit import channels
from careerkit.security import FetchError, Response


@pytest.mark.parametrize(
    "channel,url",
    [
        ("hn", "https://news.ycombinator.com/item?id=123"),
        ("yc-india", "https://www.ycombinator.com/companies/location/india"),
        ("tokyodev", "https://www.tokyodev.com/companies"),
        ("japan-dev", "https://japan-dev.com/companies"),
    ],
)
def test_valid_inputs(channel, url):
    channels.validate_channel_url(channel, url)


@pytest.mark.parametrize(
    "channel,url",
    [
        ("hn", "https://news.ycombinator.com/item?id=123&id=456"),
        ("hn", "https://news.ycombinator.com/item?id=123&p=2"),
        ("hn", "https://news.ycombinator.com/item"),
        ("hn", "http://news.ycombinator.com/item?id=1"),
        ("yc-india", "https://www.ycombinator.com/companies/location/us"),
        ("tokyodev", "https://user:password@www.tokyodev.com/companies"),
        ("japan-dev", "https://japan-dev.com.evil.example/companies"),
        ("unknown", "https://example.org"),
    ],
)
def test_unsupported_source_rejected_before_fetch(monkeypatch, channel, url):
    monkeypatch.setattr(channels, "safe_fetch", lambda *a, **k: pytest.fail("Must not fetch"))
    with pytest.raises(ValueError):
        channels.discover_channel(channel, url)


@pytest.mark.parametrize("channel", ["yc-india", "tokyodev", "japan-dev"])
def test_directory_leads_are_bounded_sourced_and_not_jobs(monkeypatch, channel):
    host, path = channels.CHANNELS[channel]
    url = f"https://{host}{path}"
    html = '<main><a href="/companies/example">Fictional Employer</a><a href="/companies/example">2 active jobs</a><a href="https://evil.example/companies/spam">Spam</a><a hidden href="/companies/hidden">Hidden</a><a href="/login">Login</a>'
    html += (
        "".join(f'<a href="/companies/example-{i}">Fictional {i}</a>' for i in range(70))
        + "</main>"
    )
    calls = []

    def fetch(target, **options):
        calls.append((target, options))
        return Response(target, html, "text/html")

    monkeypatch.setattr(channels, "safe_fetch", fetch)
    leads = channels.discover_channel(channel, url)
    assert len(leads) == 50
    assert calls == [(url, {"respect_robots": True})]
    assert leads[0]["url"] == f"https://{host}/companies/example"
    assert all(not lead["verified_opening"] and lead["retrieved_at"] for lead in leads)
    assert not any("hidden" in lead["url"] or "evil" in lead["url"] for lead in leads)


def test_hn_hiring_thread_collects_only_top_level_careers_links(monkeypatch):
    url = "https://news.ycombinator.com/item?id=123"
    html = """<span class="titleline">Ask HN: Who is hiring? (December 2026)</span>
<table><tr class="comtr"><td class="ind"><img width="0"></td><td class="commtext">
Fictional Software | Backend Engineer
<a href="https://employer.example/careers/engineer">Backend Engineer</a>
<a href="https://jobs.lever.co/example/abc">Role at ATS</a>
<a href="https://127.0.0.1/jobs/1">Unsafe</a>
<a href="https://linkedin.com/jobs/1">Social</a>
<a href="mailto:person@example.org">Email</a>
<a href="https://example.org/blog/post">Blog</a></td></tr>
<tr class="comtr"><td class="ind"><img width="40"></td><td class="commtext"><a href="https://other.example/jobs/2">Reply</a></td></tr></table>"""
    monkeypatch.setattr(channels, "safe_fetch", lambda *a, **k: Response(url, html, "text/html"))
    leads = channels.discover_channel("hn", url)
    assert [lead["url"] for lead in leads] == [
        "https://employer.example/careers/engineer",
        "https://jobs.lever.co/example/abc",
    ]
    assert all(lead["kind"] == "employer_careers_link" for lead in leads)


def test_hn_wrong_thread_and_source_redirect_fail(monkeypatch):
    url = "https://news.ycombinator.com/item?id=123"
    monkeypatch.setattr(
        channels,
        "safe_fetch",
        lambda *a, **k: Response(url, "<title>Ask HN: Who wants to be hired?</title>", "text/html"),
    )
    with pytest.raises(FetchError, match="monthly hiring"):
        channels.discover_channel("hn", url)
    monkeypatch.setattr(
        channels,
        "safe_fetch",
        lambda *a, **k: Response("https://example.org/item?id=123", "", "text/html"),
    )
    with pytest.raises(ValueError):
        channels.discover_channel("hn", url)


def test_robots_failure_does_not_try_alternative_route(monkeypatch):
    calls = []

    def denied(url, **options):
        calls.append(url)
        raise FetchError("Crawl delay is too long")

    monkeypatch.setattr(channels, "safe_fetch", denied)
    with pytest.raises(FetchError, match="manually"):
        channels.discover_channel("hn", "https://news.ycombinator.com/item?id=123")
    assert len(calls) == 1


def test_manual_html_fallback_is_offline_and_marks_provenance(monkeypatch):
    monkeypatch.setattr(channels, "safe_fetch", lambda *a, **k: pytest.fail("No network"))
    leads = channels.parse_channel_html(
        "hn",
        "https://news.ycombinator.com/item?id=123",
        '<title>Ask HN: Who is hiring? (December 2026)</title><table><tr class="comtr"><td class="ind"><img width="0"></td><td class="commtext"><a href="https://fictional.example/careers">Fictional</a></td></tr></table>',
    )
    assert leads[0]["acquisition"] == "manual_html"
    assert leads[0]["verified_opening"] is False
    with pytest.raises(FetchError, match="2 MB"):
        channels.parse_channel_html(
            "hn", "https://news.ycombinator.com/item?id=123", "x" * 2_000_001
        )


def test_relocation_lane_extracts_only_overseas_posting_links():
    from careerkit.channels import parse_channel_html

    result = parse_channel_html(
        "tokyodev-abroad",
        "https://www.tokyodev.com/jobs/apply-from-abroad",
        '<main><a href="/companies/fiction">Company</a><a href="/companies/fiction/jobs/api-engineer">API engineer</a></main>',
    )
    assert len(result) == 1
    assert result[0]["kind"] == "publisher_overseas_posting"
    assert not result[0]["verified_opening"]
