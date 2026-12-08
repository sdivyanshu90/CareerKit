"""Fictional restart and evidence reconciliation checks."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from careerkit.batch_progress import live_progress
from careerkit.cli import app


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def record(job):
    return dict(
        tracker_job_id=job,
        source_url=f"https://example.org/jobs/{job}",
        title="Fictional Engineer",
        employer="Fictional Employer",
    )


def portal(root, job):
    data = f"Fictional employer received application {job}.".encode()
    receipt = dict(
        **record(job),
        status="employer_confirmed",
        transcript_sha256=hashlib.sha256(data).hexdigest(),
        confirmation=[data.decode()],
    )
    write(root / job / "receipt.json", receipt)
    (root / job / "result.txt").write_bytes(data)
    return receipt


def test_separate_submission_and_receipt_counts_survive_restart(tmp_path):
    root = tmp_path / "fresh-30-2030-01-01"
    receipt = portal(root, "one")
    delivery = dict(
        **record("two"),
        status="sent",
        channel="email",
        recipient="jobs@example.org",
        gmail_message_id="fictional-sent-message",
    )
    write(root / "two/delivery.json", delivery)
    write(root / "two/attempt.json", delivery)
    write(root / "blocked/portal-attempt.json", {"status": "unconfirmed"})
    write(root / "parked/review.json", {"status": "ready"})
    write(
        root / "progress.json",
        dict(
            target_new_submissions=30,
            confirmed_new_submissions=1,
            total_new_submissions=2,
            remaining=28,
            confirmed=[receipt],
            sent_pending_acknowledgement=[delivery],
        ),
    )
    script = Path(__file__).resolve().parents[1] / "tools/application_status.py"
    result = subprocess.run(
        [sys.executable, str(script), "--storage", str(tmp_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "2/30 submitted" in result.stdout
    report = json.loads((root / "application-status.json").read_text())
    assert report == live_progress(root)
    assert report["confirmed"] == report["sent_awaiting_acknowledgement"] == 1
    assert report["remaining"] == 28 and not report["issues"]
    assert report["uncertain_attempts"] == ["blocked"]
    assert "jobs@example.org" not in json.dumps(report)

    # An acknowledgement can supersede a recorded send for the same application.
    write(root / "one/delivery.json", dict(delivery, **record("one"), gmail_message_id="other-id"))
    assert live_progress(root) == report


def test_board_goal_credits_only_unique_confirmed_portal_submissions(tmp_path):
    receipts = []
    for job, channel in [
        ("board", "portal"),
        ("legacy", None),
        ("email", "email"),
        ("other", None),
    ]:
        receipt = portal(tmp_path, job)
        if channel:
            receipt["channel"] = channel
            write(tmp_path / job / "receipt.json", receipt)
        if job in {"legacy", "email", "other"}:
            write(
                tmp_path / job / "journal.json",
                {
                    "url": receipt["source_url"]
                    if job != "other"
                    else record("different")["source_url"],
                    "resulting_url": receipt["source_url"],
                },
            )
        receipts.append(receipt)
    delivery = dict(
        record("sent"),
        status="sent",
        channel="email",
        recipient="jobs@example.org",
        gmail_message_id="fictional-message",
    )
    write(tmp_path / "sent/delivery.json", delivery)
    write(
        tmp_path / "pending/portal-attempt.json", dict(record("pending"), status="submit_reserved")
    )
    ledger = dict(
        target_new_submissions=10,
        confirmed_new_submissions=4,
        total_new_submissions=5,
        remaining=5,
        confirmed=receipts,
        sent_pending_acknowledgement=[delivery],
        active_search_instruction={"job_boards_only": True},
    )
    write(tmp_path / "progress.json", ledger)
    script = Path(__file__).resolve().parents[1] / "tools/application_status.py"
    result = subprocess.run(
        [sys.executable, str(script), str(tmp_path)], capture_output=True, text=True, check=True
    )
    assert "Job-board goal: 2/10 confirmed | 8 remaining" in result.stdout
    assert "All channels: 5/10 submitted" in result.stdout
    report = live_progress(tmp_path)
    assert json.loads((tmp_path / "application-status.json").read_text()) == report
    assert report.pop("board_goal") == {"confirmed": 2, "target": 10, "remaining": 8}
    assert report["remaining"] == 5 and not report["issues"]
    del ledger["active_search_instruction"]
    write(tmp_path / "progress.json", ledger)
    assert live_progress(tmp_path) == report


def test_interrupted_ledger_and_tampered_evidence_are_visible(tmp_path):
    receipt = portal(tmp_path, "one")
    write(tmp_path / "progress.json", {"target_new_submissions": 30, "confirmed": [receipt]})
    recovered = live_progress(tmp_path)
    assert recovered["confirmed"] == 1 and recovered["issues"]
    (tmp_path / "one/result.txt").write_text("Fictional unrelated document")
    result = CliRunner().invoke(app, ["applications", "progress", str(tmp_path)])
    assert result.exit_code == 1
    report = json.loads(result.stdout)
    assert report["confirmed"] == 0 and "transcript" in str(report["issues"])


def test_multiline_receipt_accepts_paragraph_spacing_and_rejects_empty_text(tmp_path):
    write(tmp_path / "progress.json", {"target_new_submissions": 10})
    receipt = portal(tmp_path, "one")
    content = "Application received\n\nThank you for applying to Fictional Systems."
    (tmp_path / "one/result.txt").write_text(content, encoding="utf-8")
    receipt.update(
        transcript_sha256=hashlib.sha256((tmp_path / "one/result.txt").read_bytes()).hexdigest()
    )
    for lines, count in [(content.splitlines(), 1), ([" ", ""], 0), ([None], 0)]:
        receipt["confirmation"] = lines
        write(tmp_path / "one/receipt.json", receipt)
        assert live_progress(tmp_path)["confirmed"] == count


def test_duplicate_delivery_id_or_posting_never_inflates_count(tmp_path):
    write(tmp_path / "progress.json", {"target_new_submissions": 30})
    for i, url, mid in [
        (1, "job-1", "m1"),
        (2, "job-1?utm_source=example", "m2"),
        (3, "job-3", "m1"),
    ]:
        row = dict(
            record(str(i)),
            source_url=f"https://example.org/{url}",
            status="sent",
            channel="email",
            recipient="jobs@example.org",
            gmail_message_id=mid,
        )
        write(tmp_path / str(i) / "delivery.json", row)
    report = live_progress(tmp_path)
    assert report["submitted"] == 1 and len(report["issues"]) >= 2


def test_official_shared_page_counts_separate_roles_and_deduplicates_aliases(tmp_path):
    write(tmp_path / "progress.json", {"target_new_submissions": 8})
    page = "https://fiction.invalid/careers"
    entries = [
        ("qa", "QA Engineer", ""),
        ("backend", "Developer", "?utm_source=a"),
        ("qa-copy", "QA Engineer", "?utm_source=b"),
        ("design", "Designer", "#design"),
    ]
    for job_id, title, suffix in entries:
        write(
            tmp_path / job_id / "delivery.json",
            dict(
                record(job_id),
                source_url=page + suffix,
                title=title,
                status="sent",
                channel="email",
                recipient="fiction@example.invalid",
                gmail_message_id="message-" + job_id,
            ),
        )
    report = live_progress(tmp_path)
    assert report["submitted"] == 3
    assert {row["title"] for row in report["roles"]} == {"QA Engineer", "Developer", "Designer"}
