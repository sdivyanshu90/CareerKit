"""Receipt-ledger acceptance tests using fictional evidence only."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from careerkit.cli import app
from careerkit.models import Job, Status, SubmissionReceipt, now
from careerkit.receipts import build_receipt, canonical_receipt_url
from careerkit.reports import report
from careerkit.storage import Store, restore_backup

runner = CliRunner()


def test_retired_free_text_writer_preserves_legacy_ledger(tmp_path):
    batch = tmp_path / "target30-new"
    batch.mkdir()
    ledger = batch / "goal-progress.json"
    original = b'{"target_total": 1, "applied": [], "recorded_applied": 0}'
    ledger.write_bytes(original)

    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).resolve().parents[1] / "tools" / "record_fresh_receipt.py"),
            "--storage",
            str(tmp_path),
            "--slug",
            "fictional-role",
            "--confirmation",
            "Only viewed a fictional posting",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "uv run career applications receipt add" in result.stderr
    assert ledger.read_bytes() == original
    assert list(batch.iterdir()) == [ledger]


def add_job(store, title="Fictional Engineer", status=Status.ready):
    job, _ = store.save_job(Job(title=title, description="Fictional posting"))
    store.status(job.id, status, "Fictional preparation")
    return job


def test_confirmation_url_canonicalization_and_rejection():
    assert (
        canonical_receipt_url("  HTTPS://Example.COM/confirm/abc?x=1#fragment  ")
        == "https://example.com/confirm/abc?x=1"
    )
    assert canonical_receipt_url("https://example.com") == "https://example.com/"
    for invalid in (
        "http://example.com/confirm",
        "https://user:secret@example.com/confirm",
        "https://localhost/confirm",
        "https://127.0.0.1/confirm",
        "https://example.com:8443/confirm",
        "not-a-url",
    ):
        with pytest.raises(ValueError):
            canonical_receipt_url(invalid)


def test_build_receipt_validates_kind_channel_and_value(tmp_path):
    with pytest.raises(ValueError, match="kind"):
        build_receipt(job_id="job", kind="postcard", value="x")
    with pytest.raises(ValueError, match="channel"):
        build_receipt(job_id="job", kind="application_id", value="x", channel="carrier-pigeon")
    with pytest.raises(ValueError, match="requires --value"):
        build_receipt(job_id="job", kind="application_id")
    with pytest.raises(ValueError, match="require --file"):
        build_receipt(job_id="job", kind="screenshot")
    screenshot = tmp_path / "confirmation.png"
    screenshot.write_bytes(b"fictional screenshot bytes")
    receipt = build_receipt(
        job_id="job",
        kind="screenshot",
        file_path=screenshot,
        channel="portal",
        observed_at="2026-11-09",
    )
    assert receipt.value == "confirmation.png"
    assert len(receipt.sha256) == 64
    assert receipt.observed_at.startswith("2026-11-09T00:00:00")
    link = tmp_path / "link.png"
    link.symlink_to(screenshot)
    with pytest.raises(ValueError, match="symlink"):
        build_receipt(job_id="job", kind="screenshot", file_path=link)


def test_receipt_model_rejects_nonstandard_port_and_private_ip():
    for value in (
        "https://example.com:8443/confirm",
        "https://127.0.0.1/confirm",
        "https://[::1]/confirm",
    ):
        with pytest.raises(ValidationError, match="private host|port 443"):
            SubmissionReceipt(
                job_id="job",
                kind="confirmation_url",
                value=value,
                sha256="0" * 64,
                observed_at=now(),
            )


def test_portal_transcript_records_exact_observed_text(tmp_path):
    from hashlib import sha256

    store = Store(tmp_path / "state")
    job = add_job(store)
    path = tmp_path / "fictional.txt"
    excerpt = "Your submission has been received."
    path.write_text(f"Fictional Careers\n{excerpt}", encoding="utf-8")
    args = dict(job_id=job.id, kind="portal_transcript", channel="portal", file_path=path)
    saved = store.add_receipt(build_receipt(**args, value=excerpt))
    assert saved.value == excerpt and saved.sha256 == sha256(path.read_bytes()).hexdigest()
    assert store.receipts(job.id)[0]["kind"] == "portal_transcript"
    for wrong in ["", "Your fictional application was accepted."]:
        with pytest.raises(ValueError, match="exact acknowledgement"):
            build_receipt(**args, value=wrong)
    with pytest.raises(ValueError, match="portal or ats"):
        build_receipt(**{**args, "channel": "email"}, value=excerpt)


def test_build_receipt_rejects_file_for_non_screenshot(tmp_path):
    evidence = tmp_path / "evidence.png"
    evidence.write_bytes(b"fictional")
    with pytest.raises(ValueError, match="only valid for screenshot"):
        build_receipt(
            job_id="job",
            kind="application_id",
            value="APP-1",
            file_path=evidence,
        )


def test_receipt_adds_evidence_and_transitions_ready_to_applied(tmp_path):
    store = Store(tmp_path / "state")
    job = add_job(store)
    receipt = build_receipt(
        job_id=job.id,
        kind="confirmation_url",
        value="https://employer.example/confirm/abc",
        channel="ats",
        note="Fictional confirmation page",
        observed_at="2026-11-09",
    )
    saved = store.add_receipt(receipt)
    assert saved.id == 1

    application = store.applications()[0]
    assert application["status"] == "applied"
    assert application["applied_at"]
    assert application["evidence"] == "receipt"
    assert application["receipts"][0]["sha256"] == receipt.sha256
    assert "Receipt recorded" in store.history(job.id)[-1]["note"]

    with pytest.raises(ValueError, match="already recorded"):
        store.add_receipt(receipt)
    assert len(store.receipts(job.id)) == 1

    removed = store.remove_receipt(saved.id)
    assert removed == {"removed": saved.id, "job_id": job.id}
    application = store.applications()[0]
    assert application["evidence"] == "self-reported"
    assert application["receipts"] == []
    assert "Receipt removed" in store.history(job.id)[-1]["note"]


def test_receipt_does_not_downgrade_later_stage(tmp_path):
    store = Store(tmp_path / "state")
    job = add_job(store, status=Status.interviewing)
    store.add_receipt(
        build_receipt(job_id=job.id, kind="application_id", value="APP-123", channel="portal")
    )
    assert store.applications()[0]["status"] == "interviewing"


def test_screenshot_duplicate_is_hash_based(tmp_path):
    store = Store(tmp_path / "state")
    job = add_job(store)
    first_file = tmp_path / "first.png"
    second_file = tmp_path / "second.png"
    first_file.write_bytes(b"same fictional image")
    second_file.write_bytes(b"same fictional image")
    store.add_receipt(build_receipt(job_id=job.id, kind="screenshot", file_path=first_file))
    with pytest.raises(ValueError, match="already recorded"):
        store.add_receipt(build_receipt(job_id=job.id, kind="screenshot", file_path=second_file))
    assert store.receipts(job.id)[0]["value"] == "first.png"


def test_cli_receipt_round_trip_and_evidence_filter(tmp_path, monkeypatch):
    state = tmp_path / "state"
    monkeypatch.setenv("CAREERKIT_HOME", str(state))
    store = Store(state)
    confirmed = add_job(store, title="Confirmed Role")
    self_reported = add_job(store, title="Self Reported Role")
    store.status(self_reported.id, Status.applied, "Candidate reports submitting")

    added = runner.invoke(
        app,
        [
            "applications",
            "receipt",
            "add",
            confirmed.id,
            "--kind",
            "confirmation_url",
            "--value",
            "https://employer.example/confirm/abc",
            "--channel",
            "portal",
            "--observed-at",
            "2026-11-09",
        ],
    )
    assert added.exit_code == 0, added.output
    receipt_id = json.loads(added.stdout)["id"]

    listed = runner.invoke(app, ["applications", "receipt", "list", confirmed.id])
    assert listed.exit_code == 0, listed.output
    assert json.loads(listed.stdout)[0]["kind"] == "confirmation_url"

    only_receipts = runner.invoke(app, ["applications", "list", "--evidence", "receipt"])
    assert only_receipts.exit_code == 0, only_receipts.output
    rows = json.loads(only_receipts.stdout)
    assert [row["job_id"] for row in rows] == [confirmed.id]

    only_reported = runner.invoke(app, ["applications", "list", "--evidence", "self-reported"])
    assert [row["job_id"] for row in json.loads(only_reported.stdout)] == [self_reported.id]

    rejected = runner.invoke(app, ["applications", "list", "--evidence", "guessed"])
    assert rejected.exit_code == 1

    removed = runner.invoke(app, ["applications", "receipt", "remove", str(receipt_id)])
    assert removed.exit_code == 0, removed.output
    assert json.loads(removed.stdout)["removed"] == receipt_id


def test_report_labels_receipt_and_self_reported(tmp_path):
    store = Store(tmp_path / "state")
    confirmed = add_job(store, title="Confirmed Role")
    add_job(store, title="Self Reported Role", status=Status.applied)
    store.add_receipt(
        build_receipt(
            job_id=confirmed.id,
            kind="confirmation_email",
            value="From: fictional employer confirmation",
            channel="email",
        )
    )
    html = report(store).read_text()
    assert "receipt (1)" in html
    assert "self-reported" in html
    assert "not independently verified" in html


def _downgrade(store, version):
    with store.connect() as db:
        if version < 5:
            db.execute("DROP TABLE watched_boards")
            db.execute("DROP TABLE watched_postings")
        if version < 4:
            db.execute("DROP TABLE submission_receipts")
        if version < 3:
            db.execute("DROP TABLE job_revisions")
        if version < 2:
            db.execute("ALTER TABLE events DROP COLUMN details")
        db.execute(f"PRAGMA user_version={version}")


@pytest.mark.parametrize("version", [1, 2, 3, 4, 5])
def test_restore_accepts_every_declared_schema_and_migrates_to_current(tmp_path, version):
    store = Store(tmp_path / "original")
    add_job(store)
    _downgrade(store, version)
    backup = tmp_path / f"v{version}.sqlite3"
    store.backup(backup)
    restored = restore_backup(backup, tmp_path / f"restored-{version}")
    with Store(restored).connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5
        assert db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='submission_receipts'"
        ).fetchone()


def test_restore_rejects_declared_v3_without_job_revisions(tmp_path):
    store = Store(tmp_path / "original")
    add_job(store)
    with store.connect() as db:
        db.execute("DROP TABLE submission_receipts")
        db.execute("DROP TABLE job_revisions")
        db.execute("PRAGMA user_version=3")
    backup = tmp_path / "missing-revisions.sqlite3"
    store.backup(backup)
    with pytest.raises(ValueError, match="compatible"):
        restore_backup(backup, tmp_path / "destination")
    assert not (tmp_path / "destination" / "careerkit.sqlite3").exists()


def test_restore_rejects_receipt_for_unknown_job_or_package(tmp_path):
    store = Store(tmp_path / "original")
    job = add_job(store)
    store.add_receipt(build_receipt(job_id=job.id, kind="application_id", value="APP-123"))

    unknown_job = tmp_path / "unknown-job.sqlite3"
    store.backup(unknown_job)
    with sqlite3.connect(unknown_job) as db:
        db.execute(
            "INSERT INTO submission_receipts"
            "(job_id,channel,kind,value,sha256,observed_at,note,created) "
            "VALUES ('missing-job','portal','application_id','APP-999',?,'2026-11-09T00:00:00+00:00','',"
            "'2026-11-09T00:00:00+00:00')",
            ("a" * 64,),
        )
    with pytest.raises(ValueError, match="broken references"):
        restore_backup(unknown_job, tmp_path / "destination-job")

    unknown_package = tmp_path / "unknown-package.sqlite3"
    store.backup(unknown_package)
    with sqlite3.connect(unknown_package) as db:
        db.execute(
            "INSERT INTO submission_receipts"
            "(job_id,package_version,channel,kind,value,sha256,observed_at,note,created) "
            "VALUES (?,99,'portal','application_id','APP-998',?,'2026-11-09T00:00:00+00:00','',"
            "'2026-11-09T00:00:00+00:00')",
            (job.id, "b" * 64),
        )
    with pytest.raises(ValueError, match="unknown package"):
        restore_backup(unknown_package, tmp_path / "destination-package")

    assert not (tmp_path / "destination-job" / "careerkit.sqlite3").exists()
    assert not (tmp_path / "destination-package" / "careerkit.sqlite3").exists()


def test_v1_migration_is_idempotent_when_details_already_exist(tmp_path):
    store = Store(tmp_path / "state")
    add_job(store)
    with store.connect() as db:
        db.execute("DROP TABLE submission_receipts")
        db.execute("DROP TABLE job_revisions")
        # Simulate an interrupted migration: user_version is still 1 but the
        # v2 column already exists.
        db.execute("PRAGMA user_version=1")
    migrated = Store(store.root)
    with migrated.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5
        assert db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='submission_receipts'"
        ).fetchone()
