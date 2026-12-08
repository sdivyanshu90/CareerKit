"""Persistence boundary regressions using fictional state only."""

import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from careerkit.applications import approve_review, draft, export_package, review, verify_export
from careerkit.models import Fact, Job, Profile
from careerkit.storage import Store, delete_data, restore_backup


def test_concurrent_initialization_and_profile_revisions(tmp_path):
    root = tmp_path / "state"

    def save(_):
        return Store(root).save_profile(Profile(name="Fictional Candidate")).revision

    with ThreadPoolExecutor(max_workers=8) as pool:
        revisions = list(pool.map(save, range(16)))
    assert sorted(revisions) == list(range(1, 17))
    assert Store(root).profile().revision == 16


def test_database_hardlink_rejected(tmp_path):
    original = Store(tmp_path / "original")
    root = tmp_path / "linked"
    root.mkdir()
    os.link(original.path, root / "careerkit.sqlite3")
    with pytest.raises(ValueError, match="hardlinks"):
        Store(root)


def test_sidecar_symlink_rejected(tmp_path):
    store = Store(tmp_path / "state")
    victim = tmp_path / "victim"
    victim.write_text("do not change")
    Path(str(store.path) + "-journal").symlink_to(victim)
    with pytest.raises(ValueError, match="symlink"):
        Store(store.root)
    assert victim.read_text() == "do not change"


def test_backup_restore_with_uri_reserved_filename(tmp_path):
    original = Store(tmp_path / "original")
    original.save_profile(Profile(name="Fictional Candidate"))
    backup = tmp_path / "backup#question.sqlite3"
    original.backup(backup)
    restored = restore_backup(backup, tmp_path / "restored")
    assert Store(restored).profile().name == "Fictional Candidate"
    assert backup.stat().st_nlink == 1


def test_restore_dangling_destination_does_not_write_elsewhere(tmp_path):
    original = Store(tmp_path / "original")
    backup = tmp_path / "backup.sqlite3"
    original.backup(backup)
    destination = tmp_path / "destination"
    destination.mkdir()
    victim = tmp_path / "victim"
    (destination / "careerkit.sqlite3").symlink_to(victim)
    with pytest.raises(ValueError):
        restore_backup(backup, destination)
    assert not victim.exists()


def test_invalid_restore_leaves_no_database(tmp_path):
    source = tmp_path / "invalid.sqlite3"
    with sqlite3.connect(source) as db:
        db.execute("PRAGMA user_version=1")
    root = tmp_path / "destination"
    with pytest.raises(ValueError, match="compatible"):
        restore_backup(source, root)
    assert not (root / "careerkit.sqlite3").exists()
    assert not list(root.glob(".careerkit-restore-*"))


def test_restore_rejects_trigger(tmp_path):
    store = Store(tmp_path / "original")
    with store.connect() as db:
        db.execute("CREATE TRIGGER evil AFTER INSERT ON profiles BEGIN DELETE FROM jobs; END")
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    with pytest.raises(ValueError, match="executable"):
        restore_backup(backup, tmp_path / "restore")


def test_delete_rejects_unrelated_database(tmp_path):
    root = tmp_path / "unrelated"
    root.mkdir()
    with sqlite3.connect(root / "careerkit.sqlite3") as db:
        db.execute("CREATE TABLE important (data TEXT)")
    documents = root / "applications"
    documents.mkdir()
    (documents / "keep.txt").write_text("keep")
    with pytest.raises(ValueError):
        delete_data(root)
    assert (documents / "keep.txt").read_text() == "keep"


def test_delete_keeps_other_files_and_external_symlink_target(tmp_path):
    store = Store(tmp_path / "state")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    (store.root / "applications").symlink_to(outside, target_is_directory=True)
    for name in ("browser-discovery", "batches"):
        (store.root / name).mkdir()
        (store.root / name / "progress.json").write_text("{}")
    (store.root / "unrelated.txt").write_text("keep")
    delete_data(store.root)
    assert not store.path.exists()
    assert (outside / "keep.txt").exists()
    assert (store.root / "unrelated.txt").exists()
    assert not (store.root / "browser-discovery").exists()
    assert not (store.root / "batches").exists()


def test_nested_repository_is_rejected_even_for_installed_package(tmp_path):
    repo = tmp_path / "checkout"
    (repo / ".git").mkdir(parents=True)
    with pytest.raises(ValueError, match="checkout"):
        Store(repo / "nested" / "state")


def test_restore_rejects_existing_sidecar_without_publishing(tmp_path):
    store = Store(tmp_path / "original")
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    root = tmp_path / "destination"
    root.mkdir()
    (root / "careerkit.sqlite3-wal").write_bytes(b"stale")
    with pytest.raises(ValueError, match="sidecars"):
        restore_backup(backup, root)
    assert not (root / "careerkit.sqlite3").exists()


def test_restore_rejects_invalid_profile_before_publishing(tmp_path):
    store = Store(tmp_path / "original")
    with store.connect() as db:
        db.execute("INSERT INTO profiles VALUES (1, '{}', 'now')")
        db.execute("UPDATE profiles SET data='not JSON'")
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    with pytest.raises(ValueError):
        restore_backup(backup, tmp_path / "destination")
    assert not (tmp_path / "destination" / "careerkit.sqlite3").exists()


def test_failed_backup_does_not_publish_partial_file(tmp_path, monkeypatch):
    from contextlib import contextmanager

    store = Store(tmp_path / "state")

    @contextmanager
    def broken_connection():
        raise sqlite3.OperationalError("simulated interruption")
        yield

    monkeypatch.setattr(store, "connect", broken_connection)
    destination = tmp_path / "backup.sqlite3"
    with pytest.raises(sqlite3.OperationalError):
        store.backup(destination)
    assert not destination.exists()
    assert not list(tmp_path.glob(".careerkit-backup-*"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_existing_database_permissions_repaired(tmp_path):
    store = Store(tmp_path / "state")
    store.path.chmod(0o644)
    Store(store.root)
    assert store.path.stat().st_mode & 0o777 == 0o600


def test_migrate_v1_and_preserve_interview_history(tmp_path):
    import json

    from careerkit.models import Job, Status

    root = tmp_path / "migration"
    store = Store(root)
    job, _ = store.save_job(Job(title="Fictional role", description="Fictional posting"))
    with store.connect() as db:
        db.execute("ALTER TABLE events DROP COLUMN details")
        db.execute("PRAGMA user_version=1")
    migrated = Store(root)
    migrated.status(job.id, Status.interviewing, interview_stage="phone")
    migrated.status(job.id, Status.interviewing, interview_stage="technical")
    history = migrated.history(job.id)
    assert json.loads(history[-2]["details"])["interview_stage"] == "phone"
    assert json.loads(history[-1]["details"])["interview_stage"] == "technical"
    assert history[0]["note"] == "Imported"


# --- G04: digest-bound assessment contract -------------------------------------


def assessment_store(tmp_path):
    from careerkit.models import Fact, Job

    store = Store(tmp_path / "assessment-state")
    profile = Profile(
        name="Fictional Candidate",
        facts=[Fact(category="skill", text="Python", approved=True)],
    )
    store.save_profile(profile)
    job, _ = store.save_job(Job(title="Engineer", description="Example", required=["Python"]))
    return store, profile, job


def test_assessment_contract_round_trip_and_replay(tmp_path):
    from careerkit.matching import evaluate

    store, profile, job = assessment_store(tmp_path)
    envelope = store.save_assessment(job.id, evaluate(profile, job))
    assert envelope["score"] > 0
    assert envelope["algorithm"]
    saved = store.assessment(job.id)
    assert saved["contract_sha256"] == envelope["contract_sha256"]
    check = store.verify_assessment(job.id)
    assert check["status"] == "verified"
    assert check["verified"]


def test_assessment_reports_input_changes_instead_of_faking_verification(tmp_path):
    from careerkit.matching import evaluate
    from careerkit.models import Fact

    store, profile, job = assessment_store(tmp_path)
    store.save_assessment(job.id, evaluate(profile, job))
    # Posting edit breaks the job digest.
    store.update_job(job.model_copy(update={"description": "New requirements"}))
    changed_job = store.verify_assessment(job.id)
    assert changed_job["status"] == "posting changed; save a new assessment"
    assert not changed_job["verified"]
    # Profile edit (new approved fact) breaks the profile digest.
    profile.facts.append(Fact(category="skill", text="Rust", approved=True))
    store.save_profile(profile)
    changed_profile = store.verify_assessment(job.id)
    assert changed_profile["status"] == "profile changed; save a new assessment"
    assert not changed_profile["verified"]


def test_assessment_detects_contract_tampering(tmp_path):
    import json

    from careerkit.matching import evaluate

    store, profile, job = assessment_store(tmp_path)
    store.save_assessment(job.id, evaluate(profile, job))
    with store.connect() as db:
        row = db.execute(
            "SELECT id,data FROM evaluations WHERE job_id=? ORDER BY id DESC LIMIT 1", (job.id,)
        ).fetchone()
        envelope = json.loads(row["data"])
        envelope["assessment"]["score"] = 99.0
        db.execute("UPDATE evaluations SET data=? WHERE id=?", (json.dumps(envelope), row["id"]))
    check = store.verify_assessment(job.id)
    assert check["status"] == "contract tampered"
    assert not check["verified"]


def test_legacy_evaluation_rows_are_not_assessment_contracts(tmp_path):
    from careerkit.matching import evaluate

    store, profile, job = assessment_store(tmp_path)
    store.save_evaluation(job.id, evaluate(profile, job))
    with pytest.raises(ValueError, match="No saved assessment contract"):
        store.assessment(job.id)


# --- F16: artifact archives in backup/restore ----------------------------------


def test_overlong_metadata_lines_never_crash_the_import():
    from careerkit.jobs import parse_job

    blob = "Company: " + ("Policybazaar Job Title: " * 40)
    job = parse_job(f"Backend Engineer\n{blob}\nRequirements\n- Python")
    assert len(job.company) <= 120
    assert job.company != blob.strip()
    assert any("over-long 'company'" in warning for warning in job.warnings)


def test_real_artifact_backup_restore_roundtrip(tmp_path):
    store = Store(tmp_path / "state")
    profile = store.save_profile(
        Profile(name="Fictional C", facts=[Fact(category="skill", text="Python", approved=True)])
    )
    job, _ = store.save_job(Job(title="Engineer", description="E", required=["Python"]))
    package = store.save_package(job.id, draft(profile, job))
    store.save_review(job.id, package["version"], review(package, profile, job))
    approve_review(store, job.id, "Fictional test approval")
    export_package(store, job.id)
    backup = tmp_path / "state.sqlite3"
    store.backup(backup)
    archive = Path(str(backup) + ".artifacts")
    assert archive.is_dir()
    manifest = json.loads((archive / "manifest.json").read_text())
    assert any(key.endswith("resume.pdf") for key in manifest["files"])
    restored = restore_backup(backup, tmp_path / "restored")
    restored_resume = restored / "applications"
    assert (restored_resume / "resume.pdf").is_file() or any(restored_resume.rglob("resume.pdf"))
    # Hashes prove the restored bytes match the exported bytes.
    check = verify_export(str(next(p for p in restored_resume.rglob("manifest.json")).parent))
    assert check["verified"]


def test_real_artifact_archive_tampering_refuses_restore(tmp_path):
    store = Store(tmp_path / "state")
    artifacts = store.root / "applications" / "job-x" / "v1" / "export-y"
    artifacts.mkdir(parents=True, mode=0o700)
    (artifacts / "resume.md").write_text("Fictional resume text")
    (artifacts / "cover_letter.md").write_text("Fictional letter text")
    backup = tmp_path / "state.sqlite3"
    store.backup(backup)
    archive = Path(str(backup) + ".artifacts")
    (archive / "applications" / "job-x" / "v1" / "export-y" / "resume.md").write_text(
        "Tampered after backup"
    )
    with pytest.raises(ValueError, match="does not match its recorded hash"):
        restore_backup(backup, tmp_path / "restored")


def test_db_only_backup_still_restores_without_artifacts(tmp_path):
    store = Store(tmp_path / "state")
    store.save_profile(
        Profile(name="Fictional C", facts=[Fact(category="skill", text="Python", approved=True)])
    )
    backup = tmp_path / "plain.sqlite3"
    store.backup(backup)
    assert not Path(str(backup) + ".artifacts").exists()
    restored = restore_backup(backup, tmp_path / "restored-plain")
    assert Store(restored).profile().name == "Fictional C"


def test_restore_recovers_notes_and_rejects_unlisted_entries_before_publication(tmp_path):
    store = Store(tmp_path / "state")
    notes = store.root / "interviews" / "fictional-job" / "notes.md"
    notes.parent.mkdir(parents=True)
    notes.write_text("Fictional candidate's interview feedback.")
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    restored = restore_backup(backup, tmp_path / "restored")
    assert (restored / notes.relative_to(store.root)).read_text() == notes.read_text()
    archive = Path(str(backup) + ".artifacts")
    manifest = json.loads((archive / "manifest.json").read_text())
    manifest["files"]["../unexpected"] = "0" * 64
    (archive / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="file list"):
        restore_backup(backup, tmp_path / "second")
    assert not (tmp_path / "second").exists()


def test_legacy_artifacts_still_restore_under_applications(tmp_path):
    import hashlib

    store = Store(tmp_path / "state")
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    archive = Path(str(backup) + ".artifacts")
    relative = "fictional-job/v1/export/letter.md"
    source = archive / relative
    source.parent.mkdir(parents=True)
    source.write_text("Fictional letter.")
    (archive / "manifest.json").write_text(
        json.dumps({"files": {relative: hashlib.sha256(source.read_bytes()).hexdigest()}})
    )
    restored = restore_backup(backup, tmp_path / "restored")
    assert (restored / "applications" / relative).read_text() == source.read_text()


def test_backup_rejects_preexisting_companion_without_publishing_database(tmp_path):
    store = Store(tmp_path / "state")
    backup = tmp_path / "private.sqlite3"
    archive = Path(str(backup) + ".artifacts")
    archive.mkdir()
    (archive / "notes.md").write_text("Prior backup")
    with pytest.raises(ValueError, match="already exists"):
        store.backup(backup)
    assert not backup.exists() and (archive / "notes.md").read_text() == "Prior backup"
