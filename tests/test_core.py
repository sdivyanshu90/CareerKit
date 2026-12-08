"""Independent acceptance and regression tests; all candidate data is fictional."""

import json
import os
import socket
import sqlite3
import stat
from pathlib import Path

import pytest
from docx import Document
from pydantic import ValidationError
from pypdf import PdfReader, PdfWriter
from typer.testing import CliRunner

from careerkit import security
from careerkit.applications import approve_review, draft, export_package, review
from careerkit.cli import app
from careerkit.jobs import parse_job
from careerkit.matching import DEFAULT_WEIGHTS, evaluate
from careerkit.models import Fact, Job, Profile, Status
from careerkit.profile import approve, load_correction, parse_resume, read_resume
from careerkit.reports import report
from careerkit.storage import Store, write_private

FIXTURES = Path(__file__).parent / "fixtures"
runner = CliRunner()


@pytest.fixture
def profile():
    candidate = Profile.model_validate_json((FIXTURES / "profile.json").read_text())
    return approve(candidate, [fact.id for fact in candidate.facts])


@pytest.fixture
def job():
    return parse_job((FIXTURES / "job.md").read_text())


def invoke(args, **kwargs):
    result = runner.invoke(app, args, **kwargs)
    assert result.exit_code == 0, (result.output, result.exception)
    return result.output


def test_profile_validation_and_fact_ids():
    with pytest.raises(ValidationError):
        Profile(schema_version=2)
    fact = Fact(id="same", category="skill", text="Python")
    with pytest.raises(ValidationError):
        Profile(facts=[fact, fact])
    with pytest.raises(ValidationError):
        Fact(category="invented-category", text="Example")
    with pytest.raises(ValidationError):
        Fact(category="skill", text="")


def test_resume_import_does_not_approve_and_retains_sections():
    candidate = parse_resume(read_resume(FIXTURES / "resume.md"))
    assert candidate.name == "Alex Example (fictional)"
    assert not any(fact.approved for fact in candidate.facts)
    assert {"contact", "experience", "achievement", "skill", "education", "project", "link"} <= {
        fact.category for fact in candidate.facts
    }
    assert any("2021–2025" in fact.text for fact in candidate.facts)


def test_corrections_revoke_approval_and_import_cannot_grant_it(profile):
    changed = profile.model_copy(deep=True)
    changed.facts[0].text = "unapproved@example.invalid"
    corrected = load_correction(profile, changed)
    assert not corrected.facts[0].approved
    assert corrected.facts[1].approved
    spoofed = load_correction(None, profile.model_copy(deep=True))
    assert not any(fact.approved for fact in spoofed.facts)
    with pytest.raises(ValueError):
        approve(profile, ["nonexistent"])


@pytest.mark.parametrize("text", ["", "  \n  ", "x" * 200001])
def test_empty_or_oversized_resume_rejected(text):
    with pytest.raises(ValueError):
        parse_resume(text)


def test_docx_paragraphs_and_tables(tmp_path):
    path = tmp_path / "fictional.docx"
    document = Document()
    document.add_paragraph("Alex Example (fictional)")
    document.add_paragraph("Experience")
    document.add_paragraph("Built Python APIs at Fictional Systems.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "SQL"
    table.cell(0, 1).text = "Testing"
    document.save(path)
    text = read_resume(path)
    assert "Python APIs" in text and "SQL" in text and "Testing" in text


def test_blank_encrypted_and_text_pdf(tmp_path):
    from careerkit.documents import render_pdf

    blank = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.write(blank)
    with pytest.raises(ValueError, match="extractable"):
        read_resume(blank)
    encrypted = tmp_path / "encrypted.pdf"
    writer.encrypt("fictional-password")
    writer.write(encrypted)
    with pytest.raises(ValueError, match="Encrypted"):
        read_resume(encrypted)
    valid = tmp_path / "valid.pdf"
    render_pdf("# Alex Example\n## Experience\nBuilt Python APIs.", valid)
    assert "Built Python APIs." in read_resume(valid)


def test_resume_symlink_and_unsupported_file(tmp_path):
    source = tmp_path / "resume.md"
    source.write_text("Alex Example\nPython")
    link = tmp_path / "link.md"
    link.symlink_to(source)
    with pytest.raises(ValueError):
        read_resume(link)
    binary = tmp_path / "resume.bin"
    binary.write_text("Alex Example")
    with pytest.raises(ValueError):
        read_resume(binary)


def test_sqlite_restart_history_dedup_and_migration(tmp_path, profile, job):
    root = tmp_path / "state"
    store = Store(root)
    assert store.save_profile(profile).revision == 1
    assert store.save_profile(profile).revision == 2
    saved, created = store.save_job(job)
    duplicate, repeated = store.save_job(job.model_copy(update={"id": "different"}))
    assert created and not repeated and duplicate.id == saved.id
    store.status(job.id, Status.applied, "Applied manually", "2030-01-02")
    restarted = Store(root)
    assert restarted.profile().revision == 2
    assert restarted.applications()[0]["status"] == "applied"
    assert restarted.applications()[0]["applied_at"]
    assert restarted.history(job.id)[-1]["note"] == "Applied manually"
    assert restarted.applications()[0]["follow_up"] == "2030-01-02"
    with restarted.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5
        db.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="newer"):
        Store(root)


def test_sqlite_rollback_foreign_keys_and_private_permissions(tmp_path):
    store = Store(tmp_path / "state")
    with pytest.raises(sqlite3.IntegrityError), store.connect() as db:
        db.execute(
            "INSERT INTO events(job_id,at,status,note) VALUES ('missing','now','applied','x')"
        )
    if os.name != "nt":
        assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
        assert stat.S_IMODE(store.root.stat().st_mode) == 0o700


def test_scores_reproducible_and_only_approved_facts_match(profile, job):
    first = evaluate(profile, job)
    second = evaluate(
        Profile.model_validate(first["inputs"]["profile"]),
        Job.model_validate(first["inputs"]["job"]),
        first["weights"],
    )
    assert first == second
    assert 0 <= first["score"] <= 100
    assert {row["requirement"] for row in first["strong_matches"]} >= {"Python", "SQL"}
    profile.facts = [fact.model_copy(update={"approved": False}) for fact in profile.facts]
    unverified = evaluate(profile, job)
    assert not unverified["strong_matches"]
    assert unverified["score"] < first["score"]


@pytest.mark.parametrize("kind", ["remote", "location", "salary", "phrase"])
def test_hard_constraints_override_weighted_score(profile, job, kind):
    if kind == "remote":
        job.arrangement = "onsite"
    elif kind == "location":
        profile.preferences.hard_location = True
        job.location = "Fictional City"
    elif kind == "salary":
        profile.preferences.hard_salary = True
        profile.preferences.salary_min = 90000
    else:
        profile.preferences.dealbreakers = ["backend services"]
    result = evaluate(profile, job)
    assert result["score"] == 0
    assert result["eligible"] is False
    assert result["dealbreakers"]
    assert result["pre_constraint_score"] > 0


def test_unknown_salary_is_uncertain_not_a_pass(profile, job):
    job.salary_max = None
    result = evaluate(profile, job)
    assert result["dimensions"]["compensation"] == 0
    assert result["uncertainties"]
    assert result["eligible"] is not True


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), -1])
def test_nonfinite_or_negative_weights_rejected(profile, job, value):
    weights = dict(DEFAULT_WEIGHTS, required=value)
    with pytest.raises(ValueError):
        evaluate(profile, job, weights)


def test_grounded_draft_review_rejects_tampering_and_revoked_facts(profile, job):
    package = draft(profile, job)
    assert all(
        claim["fact_id"] in {fact.id for fact in profile.facts if fact.approved}
        for claim in package["claims"]
    )
    assert review(package, profile)["passed"]
    tampered = {
        **package,
        "resume": package["resume"] + "Led a team of 900 people at Invented Corp.\n",
    }
    assert not review(tampered, profile)["passed"]
    profile.facts[0].approved = False
    assert not review(package, profile)["passed"]
    with pytest.raises(ValueError):
        draft(profile, job, [profile.facts[0].id])


def test_package_versions_require_new_review_and_human_approval(tmp_path, profile, job):
    store = Store(tmp_path / "state")
    store.save_profile(profile)
    store.save_job(job)
    package = store.save_package(job.id, draft(profile, job))
    with pytest.raises(ValueError):
        approve_review(store, job.id, "Candidate reviewed")
    store.save_review(job.id, package["version"], review(package, profile))
    with pytest.raises(ValueError):
        export_package(store, job.id)
    approve_review(store, job.id, "Candidate reviewed")
    result = export_package(store, job.id)
    assert "Python" in PdfReader(Path(result["directory"]) / "resume.pdf").pages[0].extract_text()
    assert (Path(result["directory"]) / "cover_letter.md").exists()
    revised = store.save_package(job.id, draft(profile, job, ["work", "python"]))
    assert revised["version"] == package["version"] + 1
    with pytest.raises(ValueError):
        export_package(store, job.id)


def test_offline_report_escapes_posting_content(tmp_path):
    store = Store(tmp_path / "state")
    store.save_job(
        Job(
            title='<img src=x onerror="alert(1)">',
            company="<script>bad()</script>",
            description="Fictional",
        )
    )
    html = report(store).read_text()
    assert "<img src=x" not in html
    assert "<script>bad()" not in html
    assert "&lt;img" in html
    assert "default-src 'none'" in html


def test_report_followup_queue_lists_due_items_and_is_never_automatic(tmp_path):
    from careerkit.models import Status

    store = Store(tmp_path / "followup-state")
    job, _ = store.save_job(Job(title="Engineer", description="Fictional", required=["Python"]))
    store.status(job.id, Status.applied, follow_up="2020-01-01")
    html = report(store).read_text()
    assert "Follow-up queue" in html
    assert "Engineer" in html
    assert "never an automatic contact" in html


def test_ranking_metrics_match_hand_cases():
    from careerkit.matching import ndcg_at_k, precision_at_k

    assert precision_at_k([1, 0, 1, 1, 0], 5) == 0.6
    assert precision_at_k([1, 1], 3) == 1.0
    assert ndcg_at_k([3, 2, 1, 0], 4) == 1.0
    assert 0 < ndcg_at_k([3, 2, 0, 1], 4) < 1
    assert ndcg_at_k([0, 0, 0], 3) == 0.0
    with pytest.raises(ValueError):
        precision_at_k([], 5)


def test_cli_end_to_end_restart_report_backup_restore(tmp_path, monkeypatch):
    home = tmp_path / "state"
    monkeypatch.setenv("CAREERKIT_HOME", str(home))
    invoke(["init"])
    invoke(["profile", "import", str(FIXTURES / "resume.md")])
    candidate = json.loads(invoke(["profile", "show"]))
    assert not any(fact["approved"] for fact in candidate["facts"])
    invoke(["profile", "approve", "--all", "--yes"])
    imported = json.loads(invoke(["jobs", "import", str(FIXTURES / "job.md")]))
    job_id = imported["job"]["id"]
    ranking = json.loads(invoke(["jobs", "rank", "--job-id", job_id]))
    assert ranking[0]["strong_matches"]
    invoke(["applications", "draft", job_id])
    invoke(["applications", "review", job_id])
    invoke(["applications", "approve", job_id, "--yes", "--version", "1"])
    exported = json.loads(invoke(["applications", "export", job_id]))
    resume_pdf = Path(exported["directory"]) / "resume.pdf"
    assert len(PdfReader(resume_pdf).pages) >= 1
    invoke(["applications", "status", job_id, "applied", "--note", "Submitted manually"])
    rows = json.loads(invoke(["applications", "list", "--status", "applied"]))
    assert rows[0]["job_id"] == job_id
    assert Path(invoke(["report"]).strip()).is_file()
    backup = tmp_path / "backup.sqlite3"
    invoke(["backup", str(backup)])
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "restored"))
    invoke(["restore", str(backup)])
    restored = json.loads(invoke(["applications", "list"]))
    assert restored[0]["status"] == "applied"
    assert json.loads(invoke(["applications", "show", job_id]))["version"] == 1


def test_existing_export_parent_permissions_unchanged(tmp_path):
    parent = tmp_path / "shared-folder"
    parent.mkdir(mode=0o755)
    before = stat.S_IMODE(parent.stat().st_mode)
    write_private(parent / "profile.json", "{}")
    assert stat.S_IMODE(parent.stat().st_mode) == before


@pytest.mark.parametrize("suffix,content", [(".docx", b"not a zip"), (".pdf", b"not a PDF")])
def test_cli_malformed_documents_fail_cleanly(tmp_path, monkeypatch, caplog, suffix, content):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "state"))
    document = tmp_path / ("malformed" + suffix)
    document.write_bytes(content)
    result = runner.invoke(app, ["profile", "import", str(document)])
    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "Traceback" not in result.output
    assert "not a" not in caplog.text


@pytest.mark.parametrize("url", ["https://LINKEDIN.COM./jobs/1", "https://www.linkedin.com/jobs/1"])
def test_linkedin_normalized_domain_rejected(monkeypatch, url):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))],
    )
    with pytest.raises(security.FetchError):
        security.validate_url(url)


def test_redirect_to_linkedin_rejected(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))],
    )
    calls = []

    def request(target):
        calls.append(target.host)
        if target.host == "example.com":
            return 302, {"location": "https://linkedin.com/jobs/1"}, b""
        return 200, {"content-type": "text/plain"}, b"Should not be fetched"

    monkeypatch.setattr(security, "_request", request)
    with pytest.raises(security.FetchError):
        security.safe_fetch("https://example.com/job")
    assert calls == ["example.com"]


@pytest.mark.parametrize("field", ["title", "company"])
@pytest.mark.parametrize("separator", ["\n", "\u2028", "\u2029"])
def test_untrusted_job_metadata_cannot_inject_new_paragraph_claims(field, separator):
    data = {"title": "Engineer", "company": "Fictional", "description": "Fictional posting"}
    data[field] = f"Engineer{separator}{separator}I led a team of 900 people at Invented Corp."
    with pytest.raises(ValidationError):
        Job(**data)


def test_private_runtime_rejects_symlink_ancestors(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(real, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        Store(linked / "state")


def test_runtime_ignores_data_in_parent_git_repository(tmp_path):
    store = Store(tmp_path / "state")
    assert (store.root / ".gitignore").read_text().strip() == "*"


def test_cli_job_correction_retains_identity_and_history(tmp_path, monkeypatch, job):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "state"))
    store = Store()
    store.save_job(job)
    store.status(job.id, Status.shortlisted, "Worth reviewing")
    changed = job.model_copy(deep=True)
    changed.required.append("Testing")
    path = tmp_path / "corrected.json"
    path.write_text(changed.model_dump_json())
    updated = json.loads(invoke(["jobs", "update", job.id, str(path)]))
    assert updated["id"] == job.id
    assert "Testing" in updated["required"]
    assert Store().applications()[0]["status"] == "shortlisted"
    assert any(event["note"] == "Worth reviewing" for event in Store().history(job.id))


def test_cli_delete_rejects_symlink_ancestor(tmp_path, monkeypatch):
    real = tmp_path / "real"
    store = Store(real / "state")
    linked = tmp_path / "linked"
    linked.symlink_to(real, target_is_directory=True)
    monkeypatch.setenv("CAREERKIT_HOME", str(linked / "state"))
    result = runner.invoke(app, ["delete", "--confirm", "DELETE"])
    assert result.exit_code != 0
    assert store.path.exists()
