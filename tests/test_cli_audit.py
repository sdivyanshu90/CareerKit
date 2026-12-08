"""Fictional acceptance tests for remaining documented command paths."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from careerkit.cli import app
from careerkit.jobs import Job

runner = CliRunner()


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "state"))
    return tmp_path


def call(args, **kwargs):
    r = runner.invoke(app, args, **kwargs)
    assert r.exit_code == 0, (r.output, r.exception)
    return r.output


def test_paste_correct_and_reapprove(state):
    p = json.loads(call(["profile", "paste"], input="Alex Example\nSkills\nPython\n"))
    assert not p["facts"][0]["approved"]
    call(["profile", "approve", "--all"], input="y\n")
    target = state / "edit.json"
    call(["profile", "export", str(target)])
    edited = json.loads(target.read_text())
    edited["facts"][0]["text"] = "SQL"
    target.write_text(json.dumps(edited))
    result = json.loads(call(["profile", "load", str(target)]))
    assert result["revision"] == 3 and not result["facts"][0]["approved"]
    call(["profile", "approve", result["facts"][0]["id"]], input="y\n")
    assert json.loads(call(["profile", "show"]))["facts"][0]["approved"]


def test_job_paste_update_history_and_interview(state):
    call(["profile", "paste"], input="Alex Example\nExperience\nBuilt fictional Python tools.\n")
    call(["profile", "approve", "--all"], input="y\n")
    j = json.loads(
        call(["jobs", "paste", "Engineer", "--company", "Fictional"], input="Required: Python")
    )["job"]
    j["required"] = ["SQL"]
    path = state / "job.json"
    path.write_text(json.dumps(j))
    call(["jobs", "update", j["id"], str(path)])
    assert json.loads(call(["jobs", "show", j["id"]]))["required"] == ["SQL"]
    call(
        [
            "applications",
            "status",
            j["id"],
            "interviewing",
            "--follow-up",
            "2030-01-01",
            "--interview-stage",
            "technical",
            "--note",
            "Fictional test",
        ]
    )
    exported = state / "tracking.json"
    call(["applications", "export-data", str(exported)])
    data = json.loads(exported.read_text())
    assert data[0]["interview_stage"] == "technical"
    assert data[0]["history"][-1]["note"] == "Fictional test"
    prep = Path(call(["interview", j["id"]]).strip()).read_text()
    assert "SQL" in prep and "Python" in prep


def test_assessment_commands_save_and_verify(state):
    call(["profile", "paste"], input="Alex Example\nSkills\nPython\n")
    call(["profile", "approve", "--all"], input="y\n")
    j = json.loads(
        call(["jobs", "paste", "Engineer", "--company", "Fictional"], input="Required: Python")
    )["job"]
    saved = json.loads(call(["applications", "assessment", "save", j["id"]]))
    assert saved["score"] >= 0 and saved["contract_sha256"]
    assert saved["assessment"]["assessment"]["completeness"] is not None
    check = json.loads(call(["applications", "assessment", "verify", j["id"]]))
    assert check["status"] == "verified" and check["verified"]


def test_search_filters_mock_provider(state, monkeypatch):
    from careerkit import cli

    monkeypatch.setattr(
        cli.GreenhouseProvider,
        "search",
        lambda self, board: [
            Job(
                title="Engineer",
                company="Fictional",
                description="Required: Python",
                arrangement="remote",
                location="Berlin",
            ),
            Job(
                title="Designer",
                company="Fictional",
                description="Required: Design",
                arrangement="onsite",
            ),
        ],
    )
    rows = json.loads(
        call(["jobs", "search", "--board", "fictional", "--role", "Engineer", "--remote", "remote"])
    )
    assert len(rows) == 1 and rows[0]["title"] == "Engineer"
    again = json.loads(call(["jobs", "search", "--board", "fictional", "--role", "Engineer"]))
    assert not again[0]["created"]


def test_doctor_actual_pdf_readiness(state):
    result = json.loads(call(["doctor"]))
    assert result["database"] == "ok" and result["pdf"]["valid"]
    assert result["pdf"]["pages"] == 1


@pytest.mark.parametrize(
    "args",
    [
        ["profile", "show"],
        ["jobs", "show", "missing"],
        ["applications", "status", "missing", "applied"],
        ["applications", "status", "missing", "interviewing", "--follow-up", "tomorrow"],
        ["jobs", "import", "file:///etc/passwd"],
        ["delete", "--confirm", "NO"],
    ],
)
def test_clean_failure_messages(state, args):
    r = runner.invoke(app, args)
    assert r.exit_code != 0
    assert "Error:" in r.output and "Traceback" not in r.output


def test_interview_prep_is_versioned_and_preserves_user_notes(state):
    call(["profile", "paste"], input="Alex Example\nExperience\nBuilt fictional Python tools.\n")
    call(["profile", "approve", "--all"], input="y\n")
    job = json.loads(
        call(["jobs", "paste", "Engineer", "--company", "Fictional"], input="Required: Python")
    )["job"]

    first = Path(call(["interview", job["id"]]).strip())
    first_text = first.read_text()
    notes = first.parent / "notes.md"
    notes.write_text("Private research and mock feedback")

    second = Path(call(["interview", job["id"]]).strip())
    assert second.parent == first.parent
    assert second != first
    assert first.read_text() == first_text
    assert second.exists()
    assert notes.read_text() == "Private research and mock feedback"


def test_cli_revoke_parent_revokes_descendant(state):
    call(
        ["profile", "paste"],
        input="Alex Example\nExperience\nExample Labs — Engineer\n• Built Python tools.\n",
    )
    profile = json.loads(call(["profile", "show"]))
    call(["profile", "approve", "--all"], input="y\n")
    parent = next(f for f in profile["facts"] if f["parent_id"] is None)
    child = next(f for f in profile["facts"] if f["parent_id"] == parent["id"])
    result = json.loads(call(["profile", "revoke", parent["id"]]))
    approved = {f["id"]: f["approved"] for f in result["facts"]}
    assert not approved[parent["id"]]
    assert not approved[child["id"]]


def test_board_seniority_and_compact_rank(state, monkeypatch):
    rows = [
        Job(
            title="Engineer " + level,
            company="Fictional",
            description="Required: Python",
            seniority=level,
            required=["Python"],
        )
        for level in ["junior", "senior"]
    ]
    monkeypatch.setattr("careerkit.cli.GreenhouseProvider.search", lambda *_: rows)
    found = json.loads(call(["jobs", "search", "--board", "fiction", "--seniority", "junior"]))
    assert [r["title"] for r in found] == ["Engineer junior"]
    assert found[0]["retrieved_at"]
    bad = runner.invoke(app, ["jobs", "search", "--board", "fiction", "--countries", "IN"])
    assert bad.exit_code == 1 and "freehire" in bad.output
    call(["profile", "paste"], input="Fictional Engineer\nSkills\nPython\n")
    full = call(["jobs", "rank"])
    compact = call(["jobs", "rank", "--summary", "--top", "1"])
    assert json.loads(compact)[0]["score"] == json.loads(full)[0]["score"]
    assert len(compact.encode()) < len(full.encode()) // 3
    assert "inputs" not in json.loads(compact)[0]
    assert set(json.loads(call(["doctor"]))["providers"]) == {"lever", "greenhouse", "freehire"}


def test_reviewed_mapping_and_paraphrase_survive_command_restarts(state):
    p = json.loads(
        call(["profile", "paste"], input="Fictional Person\nExperience\nBuilt Go services.\n")
    )
    fact_id = p["facts"][0]["id"]
    call(["profile", "approve", fact_id], input="y\n")
    mapping = json.loads(call(["profile", "mapping", fact_id, "Golang"]))
    paraphrase = json.loads(call(["profile", "paraphrase", fact_id, "Developed Go services."]))
    assert not mapping["approved"] and not paraphrase["approved"]
    call(["profile", "mapping-approve", mapping["id"]])
    call(["profile", "paraphrase-approve", paraphrase["id"]])
    reloaded = json.loads(call(["profile", "show"]))
    assert reloaded["mappings"][0]["approved"] and reloaded["paraphrases"][0]["approved"]


def test_unknown_interview_creates_no_files(state):
    result = runner.invoke(app, ["interview", "fictional-missing-id"])
    assert result.exit_code != 0
    assert not (state / "state" / "interviews").exists()


def test_private_json_exports_reject_a_git_checkout(state):
    call(["profile", "paste"], input="Fictional Person\nSkills\nPython\n")
    checkout = state / "fictional-checkout"
    (checkout / ".git").mkdir(parents=True)
    outputs = (("profile", "export"), ("applications", "export-data"))
    for group, command in outputs:
        destination = checkout / f"{group}.json"
        result = runner.invoke(app, [group, command, str(destination)])
        assert result.exit_code != 0 and not destination.exists()
