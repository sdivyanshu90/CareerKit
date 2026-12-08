"""Fictional, offline external-browser handoff contracts."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from typer.testing import CliRunner

from careerkit import browser_discovery as browse
from careerkit.browser import browser_cli
from careerkit.models import Job
from careerkit.storage import Store


@pytest.fixture
def context(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREERKIT_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(browse, "validate_url", lambda url: None)
    store = Store()
    job, _ = store.save_job(
        Job(
            title="Fictional engineer",
            description="Fictional public job",
            source_url="https://example.org/jobs/1",
        )
    )
    return store, job, tmp_path


def plan(context):
    store, job, _ = context
    return browse.create_plan(
        store, job.id, ["https://example.org"], ["remote"], "Static posting omits work arrangement"
    )


def result_file(context, request, **changes):
    result = dict(
        request_id=request["request_id"],
        canonical_url=request["url"],
        outcome="observed",
        observations=[
            dict(
                field="remote",
                value="Unknown",
                evidence="Posting does not establish remote eligibility",
            )
        ],
        tool_calls=2,
        elapsed_seconds=4,
    )
    result.update(changes)
    path = context[2] / "observation.json"
    path.write_text(json.dumps(result))
    return path


def test_plan_and_record_do_not_modify_posting_or_status(context):
    store, job, _ = context
    request = plan(context)
    assert "profile" not in request
    assert request["limits"] == dict(tool_calls=6, elapsed_seconds=60, navigations=1)
    record = browse.record_result(store, result_file(context, request))
    assert record["state"] == "recorded"
    assert store.job(job.id) == job
    assert store.applications()[0]["status"] == "discovered"
    with pytest.raises(ValueError, match="already recorded"):
        browse.record_result(store, result_file(context, request))


@pytest.mark.parametrize(
    "changes",
    [
        {"cookies": "not permitted"},
        {"raw_dom": "not permitted"},
        {"tool_calls": 7},
        {"elapsed_seconds": 61},
        {"elapsed_seconds": float("nan")},
        {"canonical_url": "https://other.example/jobs/1"},
        {"canonical_url": "file:///etc/passwd"},
        {"observations": [dict(field="sponsorship", value="Unknown", evidence="Not requested")]},
        {"observations": []},
        {"observations": [dict(field="remote", value="Yes", evidence="Hidden\x1bcontrols")]},
    ],
)
def test_rejects_unsafe_unbounded_or_unrequested_output(context, changes):
    request = plan(context)
    with pytest.raises(ValueError):
        browse.record_result(context[0], result_file(context, request, **changes))
    state = json.loads(
        (context[0].root / "browser-discovery" / f"{request['request_id']}.json").read_text()
    )
    assert state["state"] == "pending"


def test_expired_and_restricted_results(context):
    request = plan(context)
    file = context[0].root / "browser-discovery" / f"{request['request_id']}.json"
    expired = {**request, "expires_at": "2000-01-01T00:00:00+00:00"}
    file.write_text(json.dumps(expired))
    with pytest.raises(ValueError, match="expired"):
        browse.record_result(context[0], result_file(context, request))
    request = plan(context)
    saved = browse.record_result(
        context[0],
        result_file(
            context,
            request,
            outcome="restricted",
            observations=[],
            uncertainty="Login required; stopped",
        ),
    )
    assert saved["result"]["outcome"] == "restricted"


def test_concurrent_record_accepts_one_result(context):
    request = plan(context)
    path = result_file(context, request)

    def record(_):
        try:
            return browse.record_result(Store(), path)["state"]
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(record, range(4))).count("recorded") == 1


def test_cli_plan_and_record(context):
    _, job, directory = context
    runner = CliRunner()
    output = runner.invoke(
        browser_cli,
        [
            "browse-plan",
            job.id,
            "--origin",
            "https://example.org",
            "--field",
            "remote",
            "--reason",
            "JS-only public detail",
        ],
    )
    assert output.exit_code == 0, output.output
    request = json.loads(output.output)
    output = runner.invoke(browser_cli, ["browse-record", str(result_file(context, request))])
    assert output.exit_code == 0, output.output
    assert json.loads(output.output)["state"] == "recorded"


def test_cli_validation_error_does_not_echo_private_rejected_value(context):
    request = plan(context)
    output = CliRunner().invoke(
        browser_cli,
        ["browse-record", str(result_file(context, request, cookies="FICTIONAL_SECRET_COOKIE"))],
    )
    assert output.exit_code == 1
    assert "FICTIONAL_SECRET_COOKIE" not in output.output


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org/jobs/2",
        "https://example.org/jobs/1?role=another",
        "https://example.org/jobs/1#another-role",
    ],
)
def test_same_origin_wrong_requisition_rejected(context, url):
    request = plan(context)
    with pytest.raises(ValueError, match="planned requisition"):
        browse.record_result(context[0], result_file(context, request, canonical_url=url))


def test_explicitly_reviewed_target_is_bound_to_request(context):
    store, job, _ = context
    target = "https://example.org/apply/role-one"
    request = browse.create_plan(
        store,
        job.id,
        ["https://example.org"],
        ["remote"],
        "Reviewed employer application link",
        reviewed_url=target,
    )
    assert request["source_url"] == job.source_url
    assert request["explicit_target_review"]
    assert (
        browse.record_result(store, result_file(context, request, canonical_url=target))["state"]
        == "recorded"
    )
