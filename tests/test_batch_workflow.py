"""Fresh-job discovery, interruption and replacement using fictional employer boards."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from careerkit import batches as apply_batch
from careerkit.models import Fact, Job, Profile, Status
from careerkit.security import FetchError, Response
from careerkit.storage import Store

ROOT = Path(__file__).resolve().parents[1]


def role(number, **changes):
    fields = dict(
        id=f"job{number}",
        title="Backend Engineer",
        company=f"Fiction {number}",
        source="greenhouse:fiction",
        source_url=f"https://example.invalid/jobs/{number}",
        description="Backend role. Required: Python.",
        required=["Python"],
    )
    return Job(**{**fields, **changes})


@pytest.fixture
def private_store(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "store"))
    store = Store()
    store.save_profile(
        Profile(
            name="Fictional Candidate",
            facts=[
                Fact(id="skill", category="skill", text="Built Python services.", approved=True)
            ],
        )
    )
    return store


def invoke(monkeypatch, args):
    command = ["resume", *args[1:]] if args[:1] == ["--resume"] else ["search", *args]
    return apply_batch.batch_cli(args=command, standalone_mode=False) or 0


def checkpoints(store):
    return [json.loads(path.read_text()) for path in (store.root / "batches").glob("*/run.json")]


def test_fresh_scope_failed_source_duplicate_and_park(private_store, monkeypatch):
    store = private_store
    prior, _ = store.save_job(role(0))
    store.status(prior.id, Status.applied)
    # Same role and employer, distinct source URL: still a duplicate application.
    dup = role(10, company=prior.company)
    calls = []

    def search(config, board):
        calls.append(board)
        if board == "offline":
            raise FetchError("Board unavailable")
        return [dup, role(1), role(2), role(3)]

    monkeypatch.setattr(apply_batch, "live_search", search)
    first = ["--provider", "greenhouse", "--board", "offline", "--board", "other", "--count", "1"]
    assert invoke(monkeypatch, first) == 0
    (state,) = checkpoints(store)
    assert state["sources"]["0"]["state"] == "blocked"
    assert [r["job_id"] for r in state["review"]] == ["job1"]
    assert state["sources"]["1"]["exclusions"]["Previously considered role"] == 1
    assert invoke(monkeypatch, ["--resume", state["id"], "--park", "job1"]) == 0
    (resumed,) = checkpoints(store)
    assert [r["job_id"] for r in resumed["review"]] == ["job2"]
    assert len(resumed["parked"]) == 1
    assert calls == ["offline", "other"]
    assert invoke(monkeypatch, first) == 0
    (fresh,) = [s for s in checkpoints(store) if s["id"] != state["id"]]
    assert [r["job_id"] for r in fresh["review"]] == ["job3"]
    assert calls == ["offline", "other", "offline", "other"]
    assert len(store.applications(Status.applied)) == 1
    with pytest.raises(ValueError, match="No application draft"):
        store.package("job1")


def test_interrupted_run_recovers_and_skips_single_blocker(private_store, monkeypatch):
    calls = []

    def source(config, term):
        calls.append(term)
        return [role(1), role(2)]

    monkeypatch.setattr(apply_batch, "live_search", source)
    monkeypatch.setattr(
        apply_batch, "check_listing", lambda job: (_ for _ in ()).throw(KeyboardInterrupt())
    )
    assert invoke(monkeypatch, ["--query", "backend"]) != 0
    (incomplete,) = checkpoints(private_store)
    assert incomplete["sources"]["0"]["state"] == "searched"

    def check(job):
        if job.id == "job1":
            raise FetchError("Employer posting no longer exists")
        return None

    monkeypatch.setattr(apply_batch, "check_listing", check)
    invoke(monkeypatch, ["--resume", incomplete["id"]])
    (resumed,) = checkpoints(private_store)
    assert calls == ["backend"]
    assert [r["job_id"] for r in resumed["review"]] == ["job2"]
    assert resumed["skipped"][0]["reason"] == "Employer posting no longer exists"


def test_catalogue_board_landing_is_not_a_verified_role(monkeypatch):
    job = role(1, source="freehire:catalogue")

    def landing(url, *, respect_robots):
        assert respect_robots
        return Response(url, "<h1>Careers</h1><b>Apply now</b>", "text/html")

    monkeypatch.setattr(apply_batch, "safe_fetch", landing)
    assert apply_batch.check_listing(job) == "Employer page did not identify the requested role"


def test_explicit_history_and_tracker_are_only_exclusion_sources(
    private_store, tmp_path, monkeypatch
):
    history = tmp_path / "historical"
    history.mkdir()
    (history / "delivery.json").write_text(
        json.dumps({"employer": "Fiction 3", "title": "Backend Engineer"})
    )
    private_store.save_job(role(9))
    monkeypatch.setattr(apply_batch, "live_search", lambda config, term: [role(3), role(4)])
    invoke(monkeypatch, ["--query", "backend", "--history-root", str(history)])
    (state,) = checkpoints(private_store)
    assert [r["job_id"] for r in state["review"]] == ["job4"]


@pytest.mark.parametrize(
    "script",
    ["apply_forms.py", "run_batch_and_record.py", "record_batch_receipts.py", "_zoho_probe.py"],
)
def test_retired_entry_points_never_launch_browser_or_record(tmp_path, script):
    result = subprocess.run(
        [sys.executable, "-I", str(ROOT / "tools" / script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_history_uses_submitted_roles_from_other_user_selected_store(tmp_path):
    old = Store(tmp_path / "old")
    job, _ = old.save_job(role(17))
    old.status(job.id, Status.applied)
    old.save_job(role(18))
    keys = apply_batch.historical_keys(old.root)
    assert keys & apply_batch.identities(job.model_dump())
    assert not keys & apply_batch.identities(role(18).model_dump())


def test_legacy_campaign_notes_preserve_job_keys_without_reporting_damage(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    ledger = archive / "progress.json"
    confirmed, skipped = role(17).model_dump(), role(18).model_dump()
    data = {
        "confirmed": [confirmed],
        "excluded": ["Employer takes résumés by email only", skipped],
        "fresh_search_runs_2030_01_01": ["Public feed returned twelve results"],
        "replacement_screening": [{"employer": "Fictional", "reason": "Board closed"}],
        "target_history": [{"previous": 5, "new": 12}],
    }
    ledger.write_text(json.dumps(data))
    issues = []
    keys = apply_batch.historical_keys(archive, issues)
    assert not issues
    assert keys & apply_batch.identities(confirmed)
    assert keys & apply_batch.identities(skipped)

    data["confirmed"].append("corrupt receipt record")
    ledger.write_text(json.dumps(data))
    assert apply_batch.historical_keys(archive, issues) == keys
    assert issues == ["progress.json"]


def test_rate_budget_failure_defers_same_catalogue_queries(private_store, monkeypatch):
    calls = []

    def stopped(config, term):
        calls.append(term)
        raise FetchError("HTTP 429; wait")

    monkeypatch.setattr(apply_batch, "live_search", stopped)
    invoke(monkeypatch, ["--query", "python", "--query", "AI"])
    (state,) = checkpoints(private_store)
    assert calls == ["python"]
    assert state["sources"]["1"]["state"] == "deferred"


def test_page_with_closed_role_and_incidental_apply_word_is_skipped(monkeypatch):
    job = role(3, source="freehire:other")
    monkeypatch.setattr(
        apply_batch,
        "safe_fetch",
        lambda *a, **kw: Response(
            job.source_url,
            "<h1>Backend Engineer</h1><p>Previous candidates need not apply.</p>",
            "text/html",
        ),
    )
    assert apply_batch.check_listing(job) == "Application route unverified"


def test_fresh_search_reports_rejected_and_review_only(private_store, monkeypatch, capsys):
    def source(config, term):
        return [role(1, required=[]), role(2, required=["Go"])]

    monkeypatch.setattr(apply_batch, "live_search", source)
    invoke(monkeypatch, ["--query", "python", "--query", "engineer"])
    (state,) = checkpoints(private_store)
    assert state["sources"]["0"]["exclusions"] == {
        "No structured required skills": 1,
        "Insufficient required-skill evidence": 1,
    }
    assert state["sources"]["1"]["exclusions"] == {"Repeated result in this search": 2}
    assert state["review"] == []
    assert [row["source_url"] for row in state["review_only"]] == [role(1).source_url]
    assert "4 provider results, 2 distinct roles" in capsys.readouterr().out


def test_unreadable_legacy_file_reported_separately(private_store, tmp_path, monkeypatch):
    corrupt = tmp_path / "archive"
    corrupt.mkdir()
    (corrupt / "receipt.json").write_text("broken]")
    monkeypatch.setattr(apply_batch, "live_search", lambda config, term: [role(2)])
    invoke(monkeypatch, ["--query", "Python", "--history-root", str(corrupt)])
    (state,) = checkpoints(private_store)
    assert state["history_issues"] == ["receipt.json"]
    assert len(state["review"]) == 1


def test_resume_automatically_parks_uncertain_otp_and_advances(private_store, monkeypatch):
    monkeypatch.setattr(
        apply_batch, "live_search", lambda config, term: [role(1), role(2), role(3)]
    )
    invoke(monkeypatch, ["--query", "backend", "--count", "1"])
    with private_store.connect() as db:
        db.execute(
            "INSERT INTO events(job_id, at, status, note, details) VALUES(?,?,?,?,?)",
            (
                "job1",
                "2020-01-01",
                "drafting",
                "fictional event",
                json.dumps({"workflow": "browser-otp-v1", "state": "uncertain"}),
            ),
        )
    (first,) = checkpoints(private_store)
    invoke(monkeypatch, ["--resume", first["id"]])
    (state,) = checkpoints(private_store)
    assert state["parked"][0]["job_id"] == "job1"
    assert state["review"][0]["job_id"] == "job2"
    private_store.status("job2", Status.applied)
    invoke(monkeypatch, ["--resume", first["id"]])
    (after,) = checkpoints(private_store)
    assert after["handled"][0]["job_id"] == "job2"
    assert not after["review"]


def test_employer_board_location_and_country_routing(private_store, monkeypatch):
    from typer.testing import CliRunner

    class Board:
        def search(self, board):
            return [role(1, location="Bengaluru, India"), role(2, location="Austin, TX")]

    monkeypatch.setattr(apply_batch, "GreenhouseProvider", Board)
    runner = CliRunner()
    result = runner.invoke(
        apply_batch.batch_cli,
        ["search", "--provider", "greenhouse", "--board", "fiction", "--country", "in"],
    )
    assert result.exit_code == 2
    assert not checkpoints(private_store)
    result = runner.invoke(
        apply_batch.batch_cli,
        ["search", "--provider", "greenhouse", "--board", "fiction", "--location", "Bengaluru"],
    )
    assert result.exit_code == 0
    (state,) = checkpoints(private_store)
    assert [r["job_id"] for r in state["review"]] == ["job1"]


def test_partial_required_evidence_and_a_preferred_match_do_not_qualify(private_store, monkeypatch):
    incomplete = role(1, required=["Python services and queues"], preferred=["Python"])
    result = apply_batch.evaluate(private_store.profile(), incomplete)
    assert result["dimensions"]["required"] >= 0.1
    assert {row["dimension"] for row in result["strong_matches"]} == {"preferred"}
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: [incomplete, role(2)])
    invoke(monkeypatch, ["--query", "Python", "--coverage", "0.1"])
    (run,) = checkpoints(private_store)
    assert [item["job_id"] for item in run["review"]] == ["job2"]
    assert run["sources"]["0"]["exclusions"]["Insufficient required-skill evidence"] == 1


def test_excluded_sources_do_not_enter_either_queue_or_hide_an_employer_copy(
    private_store, monkeypatch
):
    listings = [
        role(1, source="freehire:LinkedIn", required=[]),
        role(2, source_url="https://jobs.LINKEDIN.com./jobs/view/2", required=[]),
        role(3, source_url="https://lnkd.in/fictional3"),
        role(4, source="freehire:LinkedIn"),
        role(5, company="Fiction 4"),
        role(6, required=[]),
    ]
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: listings)
    monkeypatch.setattr(apply_batch, "safe_fetch", lambda *a, **k: pytest.fail("Excluded listing"))
    invoke(monkeypatch, ["--query", "backend"])
    (run,) = checkpoints(private_store)
    assert [item["job_id"] for item in run["review"]] == ["job5"]
    assert [item["company"] for item in run["review_only"]] == ["Fiction 6"]
    assert run["sources"]["0"]["exclusions"]["LinkedIn source"] == 4


def test_bad_tracker_row_and_partly_damaged_prior_run_preserve_other_exclusions(
    private_store, monkeypatch
):
    applied, _ = private_store.save_job(role(1))
    private_store.status(applied.id, Status.applied)
    with private_store.connect() as db:
        db.execute("UPDATE jobs SET data='fictional malformed row' WHERE id=?", (applied.id,))
    old = private_store.root / "batches" / ("a" * 32) / "run.json"
    old.parent.mkdir(parents=True)
    old.write_text(
        json.dumps(
            {
                "review": [None, role(2).model_dump()],
                "parked": {},
                "handled": [role(3).model_dump()],
            }
        )
    )
    alias = role(99, company="A new catalogue alias", source_url=applied.source_url)
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: [alias, role(2), role(3), role(4)])
    assert invoke(monkeypatch, ["--query", "backend"]) == 0
    (run,) = [state for state in checkpoints(private_store) if state.get("id")]
    assert [item["job_id"] for item in run["review"]] == ["job4"]
    assert str(old.relative_to(old.parent.parent)) in run["history_issues"]
    assert any("careerkit.sqlite3" in issue for issue in run["history_issues"])
    assert "fictional malformed row" not in json.dumps(run)


def test_damaged_snapshots_keep_other_candidates_and_continue_unfinished_sources(
    private_store, monkeypatch, capsys
):
    calls = []

    def source(config, term):
        calls.append(term)
        if term == "third" and calls.count(term) == 1:
            raise KeyboardInterrupt
        return {"first": [role(1)], "second": [role(2), role(3)], "third": [role(1), role(4)]}[term]

    monkeypatch.setattr(apply_batch, "live_search", source)
    assert invoke(monkeypatch, ["--query", "first", "--query", "second", "--query", "third"]) != 0
    (first,) = checkpoints(private_store)
    folder = private_store.root / "batches" / first["id"]
    (folder / "source-0.json").write_text("incomplete")
    rows = json.loads((folder / "source-1.json").read_text())
    (folder / "source-1.json").write_text(
        json.dumps([None, {"score": "fictional sensitive input"}, *rows, {**rows[0], "score": []}])
    )
    (folder / "seen-1.json").write_text("[[]]")
    assert invoke(monkeypatch, ["--resume", first["id"]]) == 0
    (run,) = checkpoints(private_store)
    assert {item["job_id"] for item in run["review"]} == {"job1", "job2", "job3", "job4"}
    assert calls == ["first", "second", "third", "third"]
    assert any("source-0.json" in issue for issue in run["recovery_notes"])
    assert any("source-1.json" in issue for issue in run["recovery_notes"])
    assert "fictional sensitive input" not in json.dumps(run)
    out = capsys.readouterr().out
    assert "source-0.json is unreadable" in out
    assert "fictional sensitive input" not in out
    assert invoke(monkeypatch, ["--resume", first["id"]]) == 0
    (again,) = checkpoints(private_store)
    assert again["recovery_notes"] == run["recovery_notes"]


def test_separate_history_recovers_current_format_runs_and_readable_legacy_records(tmp_path):
    archive = tmp_path / "archive"
    run = archive / "batches" / ("d" * 32) / "run.json"
    run.parent.mkdir(parents=True)
    run.write_text(json.dumps({"review": [role(1).model_dump()], "parked": [], "handled": []}))
    (archive / "manifest.json").write_text(json.dumps([None, role(2).model_dump()]))
    (archive / "careerkit.sqlite3").write_bytes(b"damaged fictional database")
    issues = []
    excluded = apply_batch.historical_keys(archive, issues)
    assert all(apply_batch.identities(role(n).model_dump()) & excluded for n in (1, 2))
    assert issues == ["careerkit.sqlite3", "manifest.json"]


def test_unreadable_named_run_is_preserved_and_cannot_block_a_fresh_search(
    private_store, monkeypatch, capsys
):
    private = private_store.root / "batches" / ("c" * 32)
    private.mkdir(parents=True)
    path = private / "run.json"
    contents = '{"version":1,"review":[],"parked":[],"sources":{"damaged":"fixture"}}'
    path.write_text(contents)
    assert invoke(monkeypatch, ["--resume", private.name]) == 2
    assert "Start a fresh search" in capsys.readouterr().err
    assert path.read_text() == contents
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: [role(2)])
    assert invoke(monkeypatch, ["--query", "backend"]) == 0
    (fresh,) = [run for run in checkpoints(private_store) if run.get("id")]
    assert [item["job_id"] for item in fresh["review"]] == ["job2"]


def test_resume_rechecks_existing_queue_after_posting_changes(private_store, monkeypatch):
    # The provider creates an ID per fetch. The tracker keeps its existing ID
    # for this URL, even though the source snapshot retains the provider's ID.
    private_store.save_job(role(1, id="existing-id"))
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: [role(1), role(2), role(3)])
    invoke(monkeypatch, ["--query", "Python", "--count", "1", "--coverage", "0.1"])
    (first,) = checkpoints(private_store)
    assert [item["job_id"] for item in first["review"]] == ["existing-id"]
    private_store.save_job(role(1, required=["Python services and queues"], preferred=["Python"]))
    assert invoke(monkeypatch, ["--resume", first["id"], "--park", "existing-id"]) == 0
    (after,) = checkpoints(private_store)
    assert [item["job_id"] for item in after["review"]] == ["job2"]
    assert after["skipped"] == [
        {
            "job_id": "existing-id",
            "source_url": role(1).source_url,
            "reason": "Insufficient required-skill evidence",
        }
    ]
    assert private_store.job("existing-id").required == ["Python services and queues"]


def test_distinct_role_anchors_share_a_title_but_tracking_aliases_do_not_add_a_job(
    private_store, monkeypatch
):
    page = "https://fiction.invalid/careers"
    listings = [
        role(1, company="Fiction", source_url=page + "#job-alpha"),
        role(2, company="Fiction", source_url=page + "#job-beta"),
        role(3, company="Fiction", source_url=page + "?utm_source=feed#job-alpha"),
    ]
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: listings)
    assert invoke(monkeypatch, ["--query", "backend"]) == 0
    (first,) = checkpoints(private_store)
    assert [item["job_id"] for item in first["review"]] == ["job1", "job2"]
    assert first["sources"]["0"]["exclusions"] == {"Repeated result in this search": 1}
    assert invoke(monkeypatch, ["--query", "backend"]) == 0
    (fresh,) = [state for state in checkpoints(private_store) if state["id"] != first["id"]]
    assert fresh["review"] == []


def test_catalogue_pages_survive_interruption_and_keep_all_uncertain(
    private_store, monkeypatch, capsys
):
    offsets = []

    def source(config, term):
        offset = config["offset"]
        offsets.append(offset)
        if offsets == [0, 4]:
            raise KeyboardInterrupt
        return [role(i, required=[]) for i in range(offset, min(offset + 4, 7))]

    monkeypatch.setattr(apply_batch, "live_search", source)
    invoke(monkeypatch, ["--query", "backend", "--limit", "4"])
    (state,) = checkpoints(private_store)
    invoke(monkeypatch, ["--resume", state["id"]])
    (state,) = checkpoints(private_store)
    assert offsets == [0, 4, 4]
    assert len(state["review_only"]) == 7
    assert not state["review"]
    output = capsys.readouterr().out
    assert output.count("Manual review only:") == 5
    apply_batch.batch_cli(args=["uncertain", state["id"], "--offset", "5"], standalone_mode=False)
    assert [r["job_id"] for r in json.loads(capsys.readouterr().out)["rows"]] == ["job5", "job6"]


def test_repeated_page_stops_without_hiding_other_query_pages(private_store, monkeypatch):
    calls = []

    def source(config, term):
        calls.append((term, config["offset"]))
        if term == "second" and config["offset"] == 1:
            return [role(3)]
        return [role(1)]

    monkeypatch.setattr(apply_batch, "live_search", source)
    invoke(monkeypatch, ["--query", "first", "--query", "second", "--limit", "1"])
    assert calls == [("first", 0), ("second", 0), ("first", 1), ("second", 1), ("second", 2)]
    (state,) = checkpoints(private_store)
    path = private_store.root / "batches" / state["id"] / "exclusions-1.json"
    assert json.loads(path.read_text())[0]["reason"] == "Repeated result in this search"


def test_enrichment_requires_exact_role_and_preserves_gaps(private_store, monkeypatch):
    listings = [role(i, required=[], source="freehire:fiction") for i in range(1, 4)]
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: listings)
    reads = []

    def employer(url):
        reads.append(url)
        return role(1) if url == role(1).source_url else role(2, title="Different role")

    monkeypatch.setattr(apply_batch, "import_url", employer)
    monkeypatch.setattr(apply_batch, "check_listing", lambda job: None)
    invoke(monkeypatch, ["--query", "python"])
    (state,) = checkpoints(private_store)
    assert reads == [role(1).source_url, role(2).source_url]
    assert [r["job_id"] for r in state["review"]] == ["job1"]
    assert [r["job_id"] for r in state["review_only"]] == ["job2", "job3"]
    assert "Employer posting:" in private_store.job("job1").description


def test_india_access_gate_routes_review_and_exclusion(private_store, monkeypatch):
    rows = [
        role(1, location="Delhi, India"),
        role(2, location="Remote"),
        role(
            3, location="Canada", description="Required: Python. Applicants must reside in Canada."
        ),
    ]
    monkeypatch.setattr(apply_batch, "live_search", lambda *_: rows)
    invoke(monkeypatch, ["--query", "python", "--india-eligible"])
    (state,) = checkpoints(private_store)
    assert [(r["job_id"], r["access"]["route"]) for r in state["review"]] == [
        ("job1", "india_location")
    ]
    assert [r["job_id"] for r in state["review_only"]] == ["job2"]
    assert (
        state["sources"]["0"]["exclusions"]["Advertised location or authorization restriction"] == 1
    )


def test_profile_role_search_stays_global_with_known_residences(private_store, monkeypatch):
    profile = private_store.profile()
    profile.preferences.roles = ["Product Designer"]
    profile.preferences.residence_countries = ["Kenya", "Canada"]
    private_store.save_profile(profile)
    calls = []

    def source(config, term):
        calls.append((config["countries"], config["india_eligible"], term))
        return []

    monkeypatch.setattr(apply_batch, "live_search", source)
    invoke(monkeypatch, [])
    assert calls == [([], False, "Product Designer")]


def test_optional_residence_after_first_search_does_not_invalidate_run(private_store, monkeypatch):
    from typer.testing import CliRunner

    from careerkit.cli import app

    monkeypatch.setattr(apply_batch, "live_search", lambda *_: [role(1)])
    invoke(monkeypatch, ["--query", "backend"])
    (run,) = checkpoints(private_store)
    reply = CliRunner().invoke(app, ["profile", "residence", "Kenya", "Canada"])
    assert reply.exit_code == 0
    invoke(monkeypatch, ["--resume", run["id"]])
    (updated,) = checkpoints(private_store)
    assert updated["id"] == run["id"] and updated["config"]["countries"] == []
