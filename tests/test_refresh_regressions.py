"""Fictional regressions for stale package dependencies and source revisions."""

import hashlib

import pytest

from careerkit.applications import approve_review, draft, export_package, review
from careerkit.models import Fact, Job, Profile, Status
from careerkit.storage import Store


def approved_package(tmp_path):
    store = Store(tmp_path / "state")
    profile = store.save_profile(
        Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    )
    job, _ = store.save_job(Job(title="Developer", description="Example", arrangement="onsite"))
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, package["version"], review(package, profile, job))
    approve_review(store, job.id, "Fictional test approval")
    return store, profile, job, package


def test_constraint_change_blocks_old_approval_and_export(tmp_path):
    store, profile, job, package = approved_package(tmp_path)
    profile.preferences.remote = "remote"
    profile.preferences.hard_remote = True
    store.save_profile(profile)
    assert not review(package, store.profile(), job)["passed"]
    with pytest.raises(ValueError, match="Grounding checks failed"):
        approve_review(store, job.id, "Old approval cannot be reused")
    with pytest.raises(ValueError, match="requires successful review"):
        export_package(store, job.id)
    assert store.package(job.id) == package


def test_bookkeeping_revision_does_not_invalidate_package(tmp_path):
    store, profile, job, package = approved_package(tmp_path)
    profile.import_warnings.append("Import diagnostic only")
    newer = store.save_profile(profile)
    assert newer.revision > profile.revision
    assert review(package, newer, job)["passed"]


def test_new_evaluation_evidence_invalidates_previous_package(tmp_path):
    store, profile, job, package = approved_package(tmp_path)
    profile.facts.append(Fact(category="skill", text="SQL", approved=True))
    store.save_profile(profile)
    assert not review(package, store.profile(), job)["passed"]


def test_refresh_preserves_revisions_and_invalidates_old_export(tmp_path):
    store, profile, job, package = approved_package(tmp_path)
    # Give the existing opportunity a stable URL, using the correction path.
    job.source_url = "https://example.org/jobs/1"
    store.update_job(job)
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, package["version"], review(package, profile, job))
    approve_review(store, job.id, "Fictional approval of corrected posting")
    incoming = Job(title=job.title, description="Java now required", source_url=job.source_url)
    refreshed, created = store.save_job(incoming)
    assert not created and refreshed.id == job.id
    assert store.job(job.id).description == "Java now required"
    assert store.package(job.id) == package
    history = store.job_history(job.id)
    assert [r["version"] for r in history] == [1, 2, 3]
    assert history[1]["job"]["description"] == "Example"
    assert "changed" in store.history(job.id)[-1]["note"]
    with pytest.raises(ValueError, match="requires successful review"):
        export_package(store, job.id)
    reopened = Store(store.root)
    assert reopened.job_history(job.id) == history
    assert len(reopened.applications()) == 1


def test_same_content_alias_does_not_create_revision(tmp_path):
    store = Store(tmp_path / "state")
    job, _ = store.save_job(
        Job(
            title="Developer",
            description="Example",
            source_url="https://boards.greenhouse.io/example/jobs/123",
        )
    )
    incoming = Job(
        title=job.title,
        description=job.description,
        source_url="https://job-boards.greenhouse.io/example/jobs/123?utm_source=test",
    )
    returned, created = store.save_job(incoming)
    assert not created and returned == job
    assert len(store.job_history(job.id)) == 1


@pytest.mark.parametrize("anchors", [("", ""), ("#qa-engineer", "#backend-engineer")])
def test_shared_careers_page_keeps_distinct_jobs_and_legacy_application(tmp_path, anchors):
    store = Store(tmp_path / "state")
    page = "https://fiction.invalid/careers"
    quality = Job(
        title="QA Engineer", company="Fiction", description="QA role", source_url=page + anchors[0]
    )
    backend = Job(
        title="Backend Developer",
        company="Fiction",
        description="Backend role",
        source_url=page + "?utm_source=board" + anchors[1],
    )
    saved, _ = store.save_job(quality)
    store.status(saved.id, Status.applied)
    # Earlier versions stored only the digest of the fragment-free hub URL.
    legacy_key = hashlib.sha256(page.encode()).hexdigest()
    with store.connect() as db:
        db.execute("UPDATE jobs SET fingerprint=? WHERE id=?", (legacy_key, saved.id))
    newer, created = store.save_job(backend)
    assert created and newer.id != saved.id
    alias = quality.model_copy(update={"source_url": page + "?utm_campaign=fake" + anchors[0]})
    returned, created = Store(store.root).save_job(alias)
    assert not created and returned.id == saved.id
    assert store.job_history(saved.id)[0]["job"]["title"] == "QA Engineer"
    assert len(store.job_history(saved.id)) == 1
    assert [row["job_id"] for row in store.applications(Status.applied)] == [saved.id]
    assert {job.title for job in store.jobs()} == {"QA Engineer", "Backend Developer"}


def test_schema_two_migration_retains_current_posting(tmp_path):
    store = Store(tmp_path / "state")
    job, _ = store.save_job(Job(title="Developer", description="Example"))
    with store.connect() as db:
        db.execute("DROP TABLE job_revisions")
        db.execute("PRAGMA user_version=2")
    migrated = Store(store.root)
    assert migrated.job_history(job.id)[0]["job"] == job.model_dump()
    with migrated.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
    assert len(Store(store.root).job_history(job.id)) == 1


def test_job_history_cli_and_backup(tmp_path, monkeypatch):
    import json

    from typer.testing import CliRunner

    from careerkit.cli import app
    from careerkit.storage import restore_backup

    store = Store(tmp_path / "state")
    job, _ = store.save_job(Job(title="Developer", description="Original"))
    job.description = "Corrected"
    store.update_job(job)
    monkeypatch.setenv("CAREERKIT_HOME", str(store.root))
    result = CliRunner().invoke(app, ["jobs", "history", job.id])
    assert result.exit_code == 0
    assert [r["job"]["description"] for r in json.loads(result.stdout)] == ["Original", "Corrected"]
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    restore_backup(backup, tmp_path / "restored")
    assert Store(tmp_path / "restored").job_history(job.id) == store.job_history(job.id)


def test_approval_rejects_a_newer_draft_created_after_display(tmp_path):
    from careerkit.applications import digest

    store = Store(tmp_path / "state")
    profile = store.save_profile(
        Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    )
    job, _ = store.save_job(Job(title="Developer", description="Example"))
    displayed = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, displayed["version"], review(displayed, profile, job))
    newer = store.save_package(job.id, draft(profile, job))

    with pytest.raises(ValueError, match="newer draft"):
        approve_review(
            store,
            job.id,
            "Approve the displayed version",
            expected_version=displayed["version"],
            expected_sha256=digest(displayed),
        )
    for version in (displayed["version"], newer["version"]):
        assert not any(r["kind"] == "human" for r in store.reviews(job.id, version))
    assert store.applications()[0]["status"] != "ready"
    with pytest.raises(ValueError, match="requires successful review"):
        export_package(store, job.id)


def test_approval_rejects_changed_display_digest(tmp_path):
    store = Store(tmp_path / "state")
    profile = store.save_profile(
        Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    )
    job, _ = store.save_job(Job(title="Developer", description="Example"))
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, package["version"], review(package, profile, job))
    with pytest.raises(ValueError, match="Displayed package changed"):
        approve_review(
            store,
            job.id,
            "Wrong displayed content",
            expected_version=package["version"],
            expected_sha256="0" * 64,
        )
    assert not any(r["kind"] == "human" for r in store.reviews(job.id, package["version"]))


def test_cli_confirm_cannot_approve_a_draft_created_during_confirmation(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from careerkit.cli import app

    state = tmp_path / "state"
    monkeypatch.setenv("CAREERKIT_HOME", str(state))
    store = Store(state)
    profile = store.save_profile(
        Profile(facts=[Fact(category="skill", text="Python", approved=True)])
    )
    job, _ = store.save_job(Job(title="Developer", description="Example"))
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, package["version"], review(package, profile, job))

    def confirm_after_new_draft(_message):
        store.save_package(job.id, draft(store.profile(), store.job(job.id)))
        return True

    monkeypatch.setattr("careerkit.cli.typer.confirm", confirm_after_new_draft)
    result = CliRunner().invoke(app, ["applications", "approve", job.id])
    assert result.exit_code == 1, result.output
    assert "newer draft" in result.output
    assert store.applications()[0]["status"] != "ready"


def test_unattended_approval_is_bound_to_the_version_previously_displayed(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from careerkit.cli import app

    store, profile, job, first = approved_package(tmp_path)
    monkeypatch.setenv("CAREERKIT_HOME", str(store.root))
    second = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, second["version"], review(second, profile, job))
    runner = CliRunner()
    args = ["applications", "approve", job.id, "--yes"]
    unspecified = runner.invoke(app, args)
    assert unspecified.exit_code != 0 and "--version" in unspecified.output
    stale = runner.invoke(app, [*args, "--version", str(first["version"])])
    assert stale.exit_code != 0 and "different draft" in stale.output
    assert not any(r["kind"] == "human" for r in store.reviews(job.id, second["version"]))
    exact = runner.invoke(app, [*args, "--version", str(second["version"])])
    assert exact.exit_code == 0 and "Review findings" in exact.output


@pytest.mark.parametrize(
    "stage", ["applied", "interviewing", "offer", "withdrawn", "rejected", "archived"]
)
def test_preparing_revised_documents_keeps_hiring_stage(tmp_path, stage):
    from careerkit.models import Status

    store, profile, job, _ = approved_package(tmp_path)
    store.status(job.id, Status.applied)
    store.status(job.id, Status(stage))
    applied_at = store.applications()[0]["applied_at"]
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, package["version"], review(package, profile, job))
    approve_review(store, job.id, "Fictional approval", expected_version=package["version"])
    assert [e["status"] for e in store.history(job.id)[-2:]] == [stage, stage]
    record = store.applications()[0]
    assert record["status"] == stage and record["applied_at"] == applied_at


def test_export_refuses_a_version_superseded_during_rendering(tmp_path, monkeypatch):
    from careerkit import documents

    store, profile, job, first = approved_package(tmp_path)
    render = documents.render_pdf

    def render_and_revise(text, path, **options):
        if path.name == "cover_letter.pdf":
            store.save_package(job.id, draft(profile, job))
        return render(text, path, **options)

    monkeypatch.setattr(documents, "render_pdf", render_and_revise)
    with pytest.raises(ValueError, match="newer draft"):
        export_package(store, job.id, version=first["version"])
    assert not list((store.root / "applications").rglob("export-*"))
    with pytest.raises(ValueError, match="different draft"):
        export_package(store, job.id, version=first["version"])
