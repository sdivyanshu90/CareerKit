"""CLI for guarded, approval-bound portal submission plans."""

from __future__ import annotations

import json
import sqlite3
from functools import wraps
from pathlib import Path

import typer

from careerkit.portal import (
    FormDescriptor,
    PortalPlan,
    attempt_state,
    build_plan,
    finish_submission,
    origin,
    plan_digest,
    record_plan,
)
from careerkit.portal_browser import PortalBrowserError, capture, execute
from careerkit.storage import Store, private_dir, write_private

portal_cli = typer.Typer(
    help="Capture, review and execute approval-bound portal submission plans.",
    no_args_is_help=True,
)


def _guarded(function):
    @wraps(function)
    def run(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (ValueError, OSError, sqlite3.Error) as exc:
            typer.echo(f"Error: {exc}", err=True)
            raise typer.Exit(1) from None

    return run


def _output(value) -> None:
    typer.echo(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def _confirm_populated_action(plan: PortalPlan, event: dict) -> bool:
    _output({"pre_submit_review": event})
    prompt = (
        "Submit this exact populated form now?"
        if event["step_index"] == len(plan.steps) - 1
        else "Continue with this exact populated step? This may send data to the employer."
    )
    if not typer.confirm(prompt, default=False, err=True):
        raise PortalBrowserError(
            "confirmation_declined", "Final submission was declined; no submit action was taken"
        )
    return True


def _json_file(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("Choose a regular JSON file under 10 MiB")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def _output_path(store: Store, path: Path, category: str) -> Path:
    root = (store.root / category).absolute()
    selected = path.expanduser()
    if not selected.is_absolute():
        selected = root / selected
    selected = selected.absolute()
    if (
        ".." in selected.parts
        or selected == root
        or not selected.is_relative_to(root)
        or selected.is_symlink()
    ):
        raise ValueError(f"Choose an output inside CareerKit's private {category} directory")
    private_dir(selected.parent)
    return selected


def _profile_arg(store: Store, path: str) -> str:
    selected = Path(path).expanduser()
    if not selected.is_absolute():
        selected = store.root / "browser-profiles" / selected
    return str(selected.absolute())


@portal_cli.command("capture")
@_guarded
def capture_command(
    url: str = typer.Argument(...),
    profile_dir: str = typer.Option(..., "--profile-dir"),
    output: Path = typer.Option(..., "--output"),
    allow_url: list[str] = typer.Option(None, "--allow-url"),
    allow_origin: list[str] = typer.Option(None, "--allow-origin"),
    headed: bool = typer.Option(False, "--headed"),
    timeout: int = typer.Option(30_000, min=1000, max=120_000),
):
    """Capture a redacted form descriptor without filling or clicking anything."""
    store = Store()
    allowed_urls = list(dict.fromkeys([url, *(allow_url or [])]))
    allowed_origins = list(
        dict.fromkeys([*(origin(item) for item in allowed_urls), *(allow_origin or [])])
    )
    descriptor = capture(
        store,
        _profile_arg(store, profile_dir),
        url,
        allowed_urls,
        allowed_origins,
        headed=headed,
        timeout=timeout,
    )
    destination = _output_path(store, output, "portal-descriptors")
    write_private(
        destination,
        json.dumps(descriptor.model_dump(mode="json"), indent=2, ensure_ascii=False),
        replace=False,
    )
    _output(
        {
            "descriptor_path": str(destination),
            "url": descriptor.url,
            "form_count": descriptor.form_count,
            "fields": len(descriptor.fields),
            "actions": len(descriptor.actions),
            "values_captured": False,
        }
    )


@portal_cli.command("plan")
@_guarded
def plan_command(
    job_id: str = typer.Argument(...),
    version: int = typer.Option(..., "--version", min=1),
    export_dir: Path = typer.Option(..., "--export-dir"),
    mapping: Path = typer.Option(..., "--mapping"),
    descriptors: list[Path] = typer.Option(..., "--descriptor"),
    output: Path = typer.Option(..., "--output"),
):
    """Bind descriptors and approved values to an exact exported package."""
    store = Store()
    mapping_data = _json_file(mapping)
    descriptor_data = [FormDescriptor.model_validate(_json_file(path)) for path in descriptors]
    built = build_plan(
        store,
        job_id,
        version,
        str(export_dir),
        mapping_data,
        descriptor_data,
    )
    plan = built["plan"]
    destination = _output_path(store, output, "portal-plans")
    review_destination = destination.with_suffix(destination.suffix + ".review.json")
    write_private(
        destination,
        json.dumps(plan.model_dump(mode="json"), indent=2, ensure_ascii=False),
        replace=False,
    )
    write_private(
        review_destination,
        json.dumps(built["review"], indent=2, ensure_ascii=False),
        replace=False,
    )
    event = record_plan(store, plan, built["plan_sha256"], built["review_sha256"])
    _output(
        {
            "plan_path": str(destination),
            "review_path": str(review_destination),
            "plan_sha256": built["plan_sha256"],
            "review_sha256": built["review_sha256"],
            "review": built["review"],
            "attempt": event,
        }
    )


@portal_cli.command("submit")
@_guarded
def submit_command(
    job_id: str = typer.Argument(...),
    plan_path: Path = typer.Option(..., "--plan"),
    plan_sha256: str = typer.Option(..., "--plan-sha256"),
    review_sha256: str = typer.Option(..., "--review-sha256"),
    profile_dir: str = typer.Option(..., "--profile-dir"),
    note: str = typer.Option(..., "--note"),
    yes: bool = typer.Option(False, "--yes"),
    headed: bool = typer.Option(False, "--headed"),
    timeout: int = typer.Option(30_000, min=1000, max=120_000),
):
    """Execute an approved plan; applied status still requires receipt review."""
    if not yes:
        raise ValueError(
            "Submission requires explicit --yes after reviewing exact plan/review hashes"
        )
    store = Store()
    plan = PortalPlan.model_validate(_json_file(plan_path))
    if plan.job_id != job_id:
        raise ValueError("The portal plan belongs to a different job")

    def before_action(event: dict) -> bool:
        return _confirm_populated_action(plan, event)

    result = execute(
        store,
        plan,
        plan_sha256,
        review_sha256,
        note,
        _profile_arg(store, profile_dir),
        before_action=before_action,
        headed=headed,
        timeout=timeout,
    )
    _output(result)


@portal_cli.command("status")
@_guarded
def status_command(job_id: str = typer.Argument(...)):
    """Show the latest portal attempt without sensitive form values."""
    _output(attempt_state(Store(), job_id))


@portal_cli.command("cancel")
@_guarded
def cancel_command(
    job_id: str = typer.Argument(...),
    plan_path: Path = typer.Option(..., "--plan"),
    plan_sha256: str = typer.Option(..., "--plan-sha256"),
    attempt_id: str = typer.Option(..., "--attempt-id"),
    reason_code: str = typer.Option("candidate_cancelled", "--reason-code"),
):
    """Close a reserved attempt as cancelled without submitting again."""
    store = Store()
    plan = PortalPlan.model_validate(_json_file(plan_path))
    if plan.job_id != job_id or plan_digest(plan) != plan_sha256:
        raise ValueError("The cancellation plan or hash does not match")
    _output(finish_submission(store, plan, attempt_id, "cancelled", reason_code=reason_code))
