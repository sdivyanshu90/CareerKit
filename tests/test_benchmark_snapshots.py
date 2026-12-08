"""Fictional harness regressions for F14/F15; all data is invented."""

import importlib.util
import json
from pathlib import Path

import pytest

from careerkit.models import Fact, Job, Profile

HARNESS_PATH = Path(__file__).resolve().parent.parent / "tools" / "benchmark_snapshots.py"
spec = importlib.util.spec_from_file_location("benchmark_snapshots", HARNESS_PATH)
assert spec is not None and spec.loader is not None
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


def _fictional_inputs(tmp_path: Path):
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    job = Job(
        title="Fictional Developer",
        company="Fictional Corp",
        description=(
            "Fictional posting.\n"
            "Required: Python, SQL\n"
            "Responsibilities: Build Python APIs\n\n"
            "Example posting for software engineers."
        ),
    )
    job_path = snapshots / "job.json"
    job_path.write_text(job.model_dump_json())
    (snapshots / "manifest.json").write_text(json.dumps({"jobs": [{"path": str(job_path)}]}))
    profile = Profile(
        name="Alex Example (fictional)",
        facts=[
            Fact(
                id="work",
                category="experience",
                text="Software Engineer at Fictional Systems, 2021-2025. Built Python APIs.",
                approved=True,
                source="resume-derived",
                source_ref="fictional resume.md",
            ),
            Fact(
                id="python",
                category="skill",
                text="Python",
                approved=True,
                source="resume-derived",
                source_ref="fictional resume.md",
            ),
        ],
    )
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(profile.model_dump_json())
    return snapshots, profile_path


def test_run_rejects_nonempty_output_before_mutation(tmp_path):
    snapshots, profile_path = _fictional_inputs(tmp_path)
    output = tmp_path / "out"
    output.mkdir()
    (output / "sentinel.txt").write_text("keep me")
    with pytest.raises(FileExistsError, match="already exists|is nonempty"):
        harness.run(snapshots, profile_path, output)
    assert (output / "sentinel.txt").read_text() == "keep me"
    assert sorted(p.name for p in output.iterdir()) == ["sentinel.txt"]
    assert not (output / "state").exists()


def test_run_rejects_existing_empty_output_before_mutation(tmp_path):
    snapshots, profile_path = _fictional_inputs(tmp_path)
    output = tmp_path / "out"
    output.mkdir()
    with pytest.raises(FileExistsError, match="Output directory"):
        harness.run(snapshots, profile_path, output)
    assert list(output.iterdir()) == []
    assert not (output / "state").exists()


def test_run_rejects_existing_file_output_before_mutation(tmp_path):
    snapshots, profile_path = _fictional_inputs(tmp_path)
    output = tmp_path / "out"
    output.write_text("not a directory")
    with pytest.raises(FileExistsError, match="Output directory"):
        harness.run(snapshots, profile_path, output)
    assert output.read_text() == "not a directory"


def test_run_checks_output_before_reading_inputs(tmp_path):
    # Even with missing inputs, an existing output must fail first with the
    # fresh-output error, proving no mutation was attempted.
    output = tmp_path / "out"
    output.mkdir()
    (output / "sentinel.txt").write_text("baseline")
    with pytest.raises(FileExistsError, match="Output directory"):
        harness.run(tmp_path / "missing", tmp_path / "missing.json", output)
    assert (output / "sentinel.txt").read_text() == "baseline"


def test_exact_approval_error_counts_as_blocked(monkeypatch):
    def fake_export(store, job_id):
        raise ValueError(harness.APPROVAL_REQUIRED_MESSAGE)

    monkeypatch.setattr(harness, "export_package", fake_export)
    assert harness.unapproved_export_blocked(object(), "job-1") is True


def test_successful_export_is_not_blocked(monkeypatch):
    monkeypatch.setattr(
        harness,
        "export_package",
        lambda store, job_id: {"directory": "/private/fictional"},
    )
    assert harness.unapproved_export_blocked(object(), "job-1") is False


def test_wrong_value_error_propagates_from_helper(monkeypatch):
    def fake_export(store, job_id):
        raise ValueError("Storage failure unrelated to approval")

    monkeypatch.setattr(harness, "export_package", fake_export)
    with pytest.raises(ValueError, match="Storage failure unrelated to approval"):
        harness.unapproved_export_blocked(object(), "job-1")


def test_near_miss_approval_message_propagates(monkeypatch):
    def fake_export(store, job_id):
        raise ValueError(harness.APPROVAL_REQUIRED_MESSAGE + " for another reason")

    monkeypatch.setattr(harness, "export_package", fake_export)
    with pytest.raises(ValueError, match="for another reason"):
        harness.unapproved_export_blocked(object(), "job-1")


def test_non_value_error_propagates_from_helper(monkeypatch):
    def fake_export(store, job_id):
        raise RuntimeError("Renderer exploded")

    monkeypatch.setattr(harness, "export_package", fake_export)
    with pytest.raises(RuntimeError, match="Renderer exploded"):
        harness.unapproved_export_blocked(object(), "job-1")


def test_run_surfaces_wrong_export_error_instead_of_counting_it_blocked(tmp_path, monkeypatch):
    snapshots, profile_path = _fictional_inputs(tmp_path)

    def fake_export(store, job_id):
        raise ValueError("Storage failure unrelated to approval")

    monkeypatch.setattr(harness, "export_package", fake_export)
    summary = harness.run(snapshots, profile_path, tmp_path / "out")
    row = summary["jobs"][0]
    assert "Storage failure unrelated to approval" in row["error"]
    assert row.get("unapproved_export_blocked") is not True


def test_run_fresh_output_blocks_unapproved_export_and_rerun_fails(tmp_path):
    snapshots, profile_path = _fictional_inputs(tmp_path)
    output = tmp_path / "out"
    assert not output.exists()
    summary = harness.run(snapshots, profile_path, output)
    row = summary["jobs"][0]
    assert "error" not in row
    assert row["unapproved_export_blocked"] is True
    assert summary["restored_count"] == 1
    results_before = (output / "results.json").read_text()
    with pytest.raises(FileExistsError, match="Output directory"):
        harness.run(snapshots, profile_path, output)
    assert (output / "results.json").read_text() == results_before


def test_current_provider_snapshot_retains_normalized_requirements(tmp_path):
    snapshots, profile = _fictional_inputs(tmp_path)
    path = snapshots / "job.json"
    job = Job.model_validate_json(path.read_text())
    job.required = ["External API qualification exactly as grouped by provider"]
    path.write_text(job.model_dump_json())
    (snapshots / "manifest.json").write_text(
        json.dumps({"normalization": "current-provider", "jobs": [{"path": str(path)}]})
    )
    summary = harness.run(snapshots, profile, tmp_path / "out")
    assert summary["jobs"][0]["required"] == 1


def test_draft_failure_is_counted_without_losing_final_summary(tmp_path, monkeypatch):
    snapshots, profile = _fictional_inputs(tmp_path)

    def broken_draft(*args):
        raise ValueError("Fixture failed before package persistence")

    monkeypatch.setattr(harness, "draft", broken_draft)
    summary = harness.run(snapshots, profile, tmp_path / "out")
    assert "failed before package" in summary["jobs"][0]["error"]
    assert summary["resume_variants"] == 0
    assert summary["restored_count"] == 1
