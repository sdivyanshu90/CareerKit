from careerkit import discovery
from careerkit.models import Job
from careerkit.storage import Store, restore_backup


def test_watch_delta_and_search_methods_survive_restart_and_backup(tmp_path, monkeypatch):
    job = Job(
        title="Platform Builder",
        company="Fiction",
        description="Build inference APIs.",
        source_url="https://example.org/jobs/9",
    )

    class Source:
        def search(self, board):
            if board == "offline":
                raise ValueError("Board offline")
            return [job]

    monkeypatch.setitem(discovery.PROVIDERS, "ashby", Source)
    root = tmp_path / "data"
    store = Store(root)
    for board in ("fiction", "offline"):
        discovery.add_board(store, "ashby", board, "inference work", "manual")
    initial = discovery.refresh(store)
    assert initial["new"] == 1 and len(initial["errors"]) == 1
    assert discovery.refresh(Store(root))["unchanged"] == 1
    job.title = "AI Engineer"
    updated = discovery.refresh(store)
    assert updated["changed"] == 1
    assert discovery.results(store, updated["run"], "intersection", "all", 0, 1)["total"] == 1
    assert discovery.results(store, initial["run"], "title", "all", 0, 1)["total"] == 0
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    restored = Store(restore_backup(backup, tmp_path / "restore"))
    assert (
        discovery.results(restored, initial["run"], "union", "all", 0, 1)["rows"][0]["phrase"]
        == "inference APIs"
    )


def test_context_requires_stack_and_supports_adjacent_roles():
    base = Job(
        title="Field Engineer",
        description="Integrate REST APIs with customers.",
        required=["1–3 years of experience"],
    )
    assert discovery.context_match(base)
    assert not discovery.context_match(
        base.model_copy(update={"required": ["5+ years of experience"]})
    )
    assert not discovery.context_match(base.model_copy(update={"title": "Staff Field Engineer"}))
    assert not discovery.context_match(
        base.model_copy(update={"description": "Inspect machinery."})
    )


def test_reopened_role_and_failed_refresh(tmp_path, monkeypatch):
    job = Job(
        title="Software Engineer",
        company="Fiction",
        description="Develop with Python.",
        source_url="https://example.org/jobs/1",
    )
    pages = iter([[job], [], [job], None, [job]])

    class Source:
        def search(self, board):
            page = next(pages)
            if page is None:
                raise ValueError("Unavailable")
            return page

    monkeypatch.setitem(discovery.PROVIDERS, "lever", Source)
    store = Store(tmp_path / "state")
    discovery.add_board(store, "lever", "fiction", "API engineering", "manual")
    assert discovery.refresh(store)["new"] == 1
    discovery.refresh(store)
    assert discovery.refresh(store)["reopened"] == 1
    assert discovery.refresh(store)["errors"]
    assert discovery.refresh(store)["unchanged"] == 1


def test_monthly_thread_waits_entire_robots_delay(monkeypatch):
    import pytest

    from careerkit import security

    waits = []
    monkeypatch.setattr(security.time, "sleep", waits.append)
    monkeypatch.setattr(
        security,
        "safe_fetch",
        lambda *args, **kwargs: security.Response(
            "https://news.ycombinator.com/robots.txt",
            "User-agent: *\nCrawl-delay: 30",
            "text/plain",
        ),
    )
    security._robots_allowed("https://news.ycombinator.com/item?id=123")
    assert waits == [30]
    with pytest.raises(security.FetchError):
        security._robots_allowed("https://example.org/item?id=123")


def test_global_default_keeps_overseas_and_senior_nonengineering_roles(tmp_path, monkeypatch):
    job = Job(
        title="Senior Product Designer",
        description="Design research",
        location="Paris, France",
        source_url="https://example.org/design",
    )

    class Board:
        def search(self, board):
            return [job]

    monkeypatch.setitem(discovery.PROVIDERS, "ashby", Board)
    store = Store(tmp_path / "store")
    discovery.add_board(store, "ashby", "fiction", "", "manual")
    run = discovery.refresh(store)["run"]
    (row,) = discovery.results(store, run, "profile", "all", 0, 10)["rows"]
    assert row["title"] == job.title and row["access"]["status"] == "unknown"
