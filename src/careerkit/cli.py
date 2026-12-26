"""Local-first CLI with explicit approval and guarded portal submission."""

import json
import shutil
import sqlite3
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from careerkit import __version__, batches, campaign, delegation, discovery, quiet
from careerkit.applications import (
    approve_review,
    draft,
    export_package,
    review,
    verify_export,
)
from careerkit.batch_progress import live_progress
from careerkit.batches import batch_cli
from careerkit.browser import browser_cli
from careerkit.eligibility import advertised_route, india_route
from careerkit.interview import prepare
from careerkit.jobs import (
    AshbyProvider,
    FreehireProvider,
    GreenhouseProvider,
    LeverProvider,
    filter_jobs,
    import_url,
    parse_job,
)
from careerkit.matching import evaluate
from careerkit.models import Job, Profile, Status
from careerkit.portal_cli import portal_cli
from careerkit.profile import (
    add_mapping,
    add_paraphrase,
    approve,
    approve_mapping,
    approve_paraphrase,
    load_correction,
    parse_resume,
    read_resume,
    revoke,
)
from careerkit.receipts import build_receipt
from careerkit.reports import report as make_report
from careerkit.storage import Store, validate_storage_root, write_private


def _provider(name: str):
    name = (name or "").strip().casefold()
    if name == "greenhouse":
        return GreenhouseProvider()
    if name in {"lever", "lever-eu"}:
        return LeverProvider(europe=name == "lever-eu")
    if name == "ashby":
        return AshbyProvider()
    raise ValueError("Provider must be greenhouse, lever, lever-eu or ashby")


app = typer.Typer(
    help="CareerKit: local, evidence-grounded workflows for Codex.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
profiles = typer.Typer(help="Import, correct and approve candidate facts.", no_args_is_help=True)
jobs = typer.Typer(help="Import and evaluate untrusted job postings.", no_args_is_help=True)
applications = typer.Typer(
    help="Draft, review, export and track opportunities.", no_args_is_help=True
)
receipts = typer.Typer(
    help="Record candidate-supplied evidence that an application reached an employer.",
    no_args_is_help=True,
)
app.add_typer(profiles, name="profile")
app.add_typer(batch_cli, name="batch")
app.add_typer(browser_cli, name="browser")
browser_cli.add_typer(portal_cli, name="submission")
app.add_typer(jobs, name="jobs")
app.add_typer(applications, name="applications")
applications.add_typer(receipts, name="receipt")


def output(value):
    typer.echo(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def guarded(function):
    """Preserve Typer signatures while giving privacy-safe operational errors."""
    from functools import wraps

    @wraps(function)
    def call(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (ValueError, OSError, sqlite3.Error, KeyError) as exc:
            from pydantic import ValidationError

            if isinstance(exc, ValidationError):
                message = "; ".join(
                    f"{'.'.join(map(str, e['loc']))}: {e['msg']}"
                    for e in exc.errors(include_input=False)
                )
            else:
                message = str(exc)
            typer.echo(f"Error: {message}", err=True)
            raise typer.Exit(1) from None

    return call


def json_file(path: Path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("Choose a regular JSON file under 10 MiB")
    return json.loads(path.read_text(encoding="utf-8"))


@batch_cli.command("status")
@guarded
def campaign_status(run_id: str | None = typer.Argument(None)):
    """Reconcile a campaign against local portal attempts and candidate receipts."""
    store = Store()
    output(campaign.status(store, run_id or quiet.latest(store)))


@batch_cli.command("permit")
@guarded
def install_permit(
    path: Path, allow_submissions: bool = typer.Option(False, "--allow-submissions")
):
    """Install a candidate-authored submission scope for future quiet campaigns."""
    if not allow_submissions:
        raise ValueError("A standing permit requires explicit --allow-submissions")
    store = Store()
    with batches.batch_lock(store):
        permit = delegation.install(store, path)
    output(
        {
            "permit_sha256": permit.digest(),
            "expires_at": permit.expires_at,
            "max_attempts": permit.max_attempts,
            "rules": len(permit.rules),
        }
    )


@batch_cli.command("revoke-permit")
@guarded
def revoke_permit():
    """Stop subsequent delegated actions, including on resume."""
    delegation.revoke(Store())


@batch_cli.command("continue")
@guarded
def continue_quiet(
    run_id: str | None = typer.Argument(None),
    add_run: str | None = typer.Option(None, help="Link selections from a fresh search"),
    prepare_only: bool = typer.Option(
        False,
        "--prepare-only",
        help="Move an interactive campaign into local-only quiet preparation",
    ),
):
    """Continue a quiet target, defaulting to the last quiet run."""
    store = Store()
    with batches.batch_lock(store):
        state = batches.load_run(store, run_id or quiet.latest(store))
        if not state.get("campaign"):
            raise ValueError("Choose an application campaign")
        if not state.get("quiet") and not prepare_only:
            raise ValueError("Use batch next for interactive campaigns")
        if add_run:
            if campaign._snapshot(store, state)["stage"] == "complete":
                raise ValueError("The campaign already reached its target")
            campaign._join(store, state, add_run)
            state["exhausted"] = False
            campaign._save(store, state)
        if not state.get("quiet"):
            return quiet.start(store, state, prepare_only=True)
        if prepare_only:
            state["quiet"]["permit"] = None
            campaign._save(store, state)
        quiet.drive(store, state)


@batch_cli.command("include")
@guarded
def campaign_include(run_id: str, job_id: str):
    """Associate one fresh standalone portal attempt with an existing campaign."""
    output(campaign.include(Store(), run_id, job_id))


@batch_cli.command("next")
@guarded
def campaign_next(
    run_id: str,
    park: list[str] = typer.Option(None, help="Skip a blocked job and select a replacement"),
    add_run: str | None = typer.Option(None, help="Include another fresh search's selections"),
):
    """Advance a named search to its next review, export, portal or evidence step."""
    store = Store()
    with batches.batch_lock(store):
        output(campaign.advance(store, batches.load_run(store, run_id), park or [], add_run))


@batch_cli.command("portal")
@guarded
def campaign_portal(
    run_id: str,
    job_id: str,
    confirmation_selector: str | None = None,
    confirmation_text: str | None = None,
    observe_seconds: int | None = typer.Option(
        None, min=5, max=120, help="View an unknown result in headed mode and keep it unconfirmed"
    ),
    descriptor: Path | None = None,
    mapping: Path | None = None,
    headed: bool = False,
):
    """Inspect the saved form or complete a captured mapping, then show the exact plan."""
    store = Store()
    with batches.batch_lock(store):
        output(
            campaign.prepare_portal(
                store,
                run_id,
                job_id,
                descriptor=descriptor,
                mapping=mapping,
                confirmation_selector=confirmation_selector,
                confirmation_text=confirmation_text,
                observe_seconds=observe_seconds,
                headed=headed,
            )
        )


@batch_cli.command("submit")
@guarded
def campaign_submit(
    run_id: str,
    job_id: str,
    plan_sha256: str = typer.Option(..., "--plan-sha256"),
    review_sha256: str = typer.Option(..., "--review-sha256"),
    note: str = typer.Option(..., "--note"),
    yes: bool = typer.Option(False, "--yes"),
    headed: bool = False,
):
    """Reserve one authorized plan and ask for final confirmation after filling."""
    output(
        campaign.submit(
            Store(),
            run_id,
            job_id,
            plan_sha256=plan_sha256,
            review_sha256=review_sha256,
            note=note,
            yes=yes,
            headed=headed,
        )
    )


@app.command()
@guarded
def init():
    """Initialize private local SQLite storage."""
    store = Store()
    output(
        {
            "storage": str(store.root),
            "version": __version__,
            "next": "career profile import resume.md",
        }
    )


@profiles.command("import")
@guarded
def profile_import(path: Path):
    """Extract PDF/DOCX/Markdown/TXT into unapproved facts."""
    store = Store()
    profile = store.save_profile(parse_resume(read_resume(path), path.name))
    output(profile.model_dump())


@profiles.command("paste")
@guarded
def profile_paste():
    """Read resume text from stdin (pipe or paste then EOF)."""
    import sys

    text = sys.stdin.read(200001)
    output(Store().save_profile(parse_resume(text)).model_dump())


@profiles.command("show")
@guarded
def profile_show():
    output(Store().profile().model_dump())


@profiles.command("residence")
@guarded
def profile_residence(countries: list[str] = typer.Argument(...)):
    """Record the candidate's stated countries of residence without filtering searches."""
    values = list(dict.fromkeys(c.strip() for c in countries))
    if not all(values):
        raise ValueError("Supply at least one country name")
    store = Store()
    profile = store.profile()
    profile.preferences.residence_countries = values
    store.save_profile(profile)
    output({"residence_countries": values, "search_scope": "global"})


@profiles.command("export")
@guarded
def profile_export(destination: Path):
    """Export private profile JSON for editing; destination is explicit."""
    if destination.exists():
        raise ValueError("Destination exists; choose a new file")
    validate_storage_root(destination.absolute().parent)
    write_private(
        destination.absolute(), Store().profile().model_dump_json(indent=2), replace=False
    )
    typer.echo(str(destination))


@profiles.command("load")
@guarded
def profile_load(path: Path):
    """Load corrected profile JSON. Changed/new facts require reapproval."""
    store = Store()
    try:
        current = store.profile()
    except ValueError:
        current = None
    profile = load_correction(current, Profile.model_validate(json_file(path)))
    output(store.save_profile(profile).model_dump())


@profiles.command("approve")
@guarded
def profile_approve(
    ids: Annotated[list[str] | None, typer.Argument()] = None,
    all_facts: bool = typer.Option(False, "--all"),
    yes: bool = typer.Option(False, "--yes"),
):
    """Approve inspected facts; --yes attests that the candidate confirmed them."""
    store = Store()
    profile = store.profile()
    selected = [f.id for f in profile.facts] if all_facts else (ids or [])
    if not selected:
        raise ValueError("Select fact IDs or --all after inspecting profile show")
    if not yes and not typer.confirm("Have you checked and confirmed these candidate facts?"):
        raise typer.Abort()
    output(store.save_profile(approve(profile, selected)).model_dump())


@profiles.command("revoke")
@guarded
def profile_revoke(fact_id: str):
    store = Store()
    profile = store.profile()
    fact = next((f for f in profile.facts if f.id == fact_id), None)
    if fact is None:
        raise ValueError("Unknown fact ID")
    output(store.save_profile(revoke(profile, [fact_id])).model_dump())


@profiles.command("mapping")
@guarded
def profile_mapping(
    fact_id: str,
    requirement: str,
    support: str = typer.Option("full", help="full earns evidence credit; partial never does"),
    rationale: str = "",
):
    """Register a reviewed mapping; it earns nothing until `mapping-approve`."""
    store = Store()
    profile = store.save_profile(
        add_mapping(store.profile(), requirement, fact_id, support, rationale)
    )
    output(profile.mappings[-1].model_dump())


@profiles.command("mapping-approve")
@guarded
def profile_mapping_approve(entry_id: str):
    """Approve one reviewed mapping; approval is explicit and revocable."""
    store = Store()
    profile = store.save_profile(approve_mapping(store.profile(), entry_id))
    entry = next(m for m in profile.mappings if m.id == entry_id)
    output(entry.model_dump())


@profiles.command("paraphrase")
@guarded
def profile_paraphrase(
    fact_id: str,
    text: str,
    rationale: str = "",
):
    """Register a guard-checked paraphrase of one approved fact."""
    store = Store()
    profile = store.save_profile(add_paraphrase(store.profile(), fact_id, text, rationale))
    output(profile.paraphrases[-1].model_dump())


@profiles.command("paraphrase-approve")
@guarded
def profile_paraphrase_approve(entry_id: str):
    """Approve one paraphrase; letters record the dependency for review."""
    store = Store()
    profile = store.save_profile(approve_paraphrase(store.profile(), entry_id))
    entry = next(p for p in profile.paraphrases if p.id == entry_id)
    output(entry.model_dump())


@jobs.command("import")
@guarded
def job_import(source: str, title: str | None = None, company: str = "Unknown"):
    """Import HTTPS URL or local TXT/MD/JSON posting; failure offers paste fallback."""
    if "://" in source:
        job = import_url(source)
    else:
        path = Path(source)
        job = (
            Job.model_validate(json_file(path))
            if path.suffix.lower() == ".json"
            else parse_job(read_resume(path), title=title, company=company)
        )
    job, created = Store().save_job(job)
    output({"job": job.model_dump(), "created": created})


@jobs.command("paste")
@guarded
def job_paste(title: str, company: str = "Unknown"):
    import sys

    text = sys.stdin.read(200001)
    job, created = Store().save_job(parse_job(text, title=title, company=company))
    output({"job": job.model_dump(), "created": created})


@jobs.command("show")
@guarded
def job_show(job_id: str):
    output(Store().job(job_id).model_dump())


@jobs.command("history")
@guarded
def job_history(job_id: str):
    """Inspect immutable posting revisions, including changed reimports."""
    output(Store().job_history(job_id))


@jobs.command("search")
@guarded
def job_search(
    board: str | None = typer.Option(
        None, help="Employer board token (greenhouse, lever, lever-eu, ashby)"
    ),
    provider: str = typer.Option(
        "greenhouse", help="greenhouse, lever, lever-eu, ashby or freehire"
    ),
    index_first: bool = typer.Option(
        False, help="Greenhouse lightweight index and up to 20 matching requisitions"
    ),
    query: str = typer.Option("", help="Free-text search (freehire)"),
    countries: str = typer.Option("", help="Comma-separated country codes, e.g. IN (freehire)"),
    seniority: str = typer.Option("", help="Board seniority or comma-separated freehire levels"),
    work_mode: str = typer.Option("", help="Comma-separated remote/onsite/hybrid (freehire)"),
    limit: int | None = typer.Option(None, min=1, max=200, help="Maximum results to return"),
    role: str = "",
    location: str = "",
    remote: str | None = None,
    seniority_filter: str = "",
    salary_min: float | None = None,
    currency: str | None = None,
):
    """Search one public source (Greenhouse, Lever or the freehire catalogue)."""
    catalogue = provider.strip().casefold() == "freehire"
    if not catalogue and (query or countries or work_mode):
        raise ValueError(
            "--query, --countries and --work-mode require --provider freehire. "
            "Use --role, --location and --remote on employer boards."
        )
    if catalogue and board:
        raise ValueError("--board is for Greenhouse and Lever employer boards")
    if not catalogue and seniority and seniority_filter and seniority != seniority_filter:
        raise ValueError("Choose one board seniority with --seniority")
    if index_first and (
        provider.strip().casefold() != "greenhouse" or not board or not role.strip()
    ):
        raise ValueError("--index-first requires a Greenhouse board and --role")
    source_jobs = (
        GreenhouseProvider().search_index(board, role, min(limit or 20, 20))
        if index_first
        else _search_source(
            provider,
            board,
            query=query,
            countries=countries,
            seniority=seniority,
            work_mode=work_mode,
            limit=limit or 50,
        )
    )
    found = filter_jobs(
        source_jobs,
        role=role,
        location=location,
        remote=remote,
        seniority=seniority_filter or ("" if catalogue else seniority),
        salary_min=salary_min,
        currency=currency,
    )
    store = Store()
    result = []
    for job in found[:limit]:
        saved, created = store.save_job(job)
        result.append(
            {
                "id": saved.id,
                "title": saved.title,
                "company": saved.company,
                "created": created,
                "source_url": saved.source_url,
                **({"apply_url": saved.apply_url} if saved.apply_url else {}),
                "retrieved_at": saved.retrieved_at,
                "warnings": saved.warnings,
            }
        )
    output(result)


def _search_source(
    provider: str,
    board: str | None,
    *,
    query: str = "",
    countries: str = "",
    seniority: str = "",
    work_mode: str = "",
    limit: int = 50,
) -> list:
    name = (provider or "").strip().casefold()
    if name in {"greenhouse", "lever", "lever-eu", "ashby"}:
        if not board:
            raise ValueError(f"{name.capitalize()} search needs a board token")
        return _provider(name).search(board)
    if name == "freehire":
        return FreehireProvider().search(
            query,
            countries=[value for value in countries.split(",") if value] or None,
            seniority=[value for value in seniority.split(",") if value] or None,
            work_mode=[value for value in work_mode.split(",") if value] or None,
            limit=limit,
        )
    raise ValueError("Provider must be greenhouse, lever, lever-eu, ashby or freehire")


@jobs.command("update")
@guarded
def job_update(job_id: str, path: Path):
    """Load corrected structured job JSON; preserves previous evaluation/draft snapshots."""
    job = Job.model_validate(json_file(path))
    if job.id != job_id:
        raise ValueError("Posting JSON id must match the selected job")
    output(Store().update_job(job).model_dump())


@jobs.command("access")
@guarded
def job_access(job_id: str, current_city: str | None = None, india_eligible: bool = False):
    """Explain advertised geographic scope; opt into the India authorization assessment."""
    store = Store()
    job = store.job(job_id)
    profile = store.optional_profile()
    output(
        {
            "source_url": job.source_url,
            "title": job.title,
            "location": job.location,
            "eligibility": india_route(job, current_city)
            if india_eligible
            else advertised_route(job, profile.preferences.residence_countries if profile else []),
        }
    )


@jobs.command("rank")
@guarded
def job_rank(
    job_id: Annotated[str | None, typer.Argument()] = None,
    weights: Path | None = None,
    selected_job: str | None = typer.Option(None, "--job-id", hidden=True),
    summary: bool = typer.Option(False, help="Print concise scores and gap counts."),
    top: int | None = typer.Option(None, min=1, help="Limit printed rows after ranking."),
):
    """Save reproducible scores, evidence, gaps and complete input snapshots."""
    store = Store()
    job_id = job_id or selected_job
    profile = store.profile()
    results = []
    for job in [store.job(job_id)] if job_id else store.jobs():
        result = evaluate(profile, job, json_file(weights) if weights else None)
        store.save_evaluation(job.id, result)
        if summary:
            results.append(
                {
                    "job_id": job.id,
                    "company": job.company,
                    "title": job.title,
                    "score": result["score"],
                    "eligible": result["eligible"],
                    "matched": len(result["strong_matches"]),
                    "gaps": len(result["gaps"]),
                    "next_action": result["next_action"],
                }
            )
        else:
            results.append({"job_id": job.id, **result})
    output(sorted(results, key=lambda r: -r["score"])[:top])


@applications.command("progress")
@guarded
def application_progress(directory: Path):
    """Reconcile a live batch checkpoint with its saved portal and delivery evidence."""
    result = live_progress(directory)
    output(result)
    if result["issues"]:
        raise typer.Exit(1)


@applications.command("list")
@guarded
def applications_list(
    status: Status | None = None,
    evidence: str | None = typer.Option(
        None, help="Filter by evidence: receipt, self-reported or none"
    ),
):
    if evidence not in (None, "receipt", "self-reported", "none"):
        raise ValueError("Evidence filter must be receipt, self-reported or none")
    rows = Store().applications(status)
    output([row for row in rows if evidence is None or row["evidence"] == evidence])


@applications.command("status")
@guarded
def application_status(
    job_id: str,
    status: Status,
    note: str = "",
    follow_up: str | None = None,
    interview_stage: str | None = None,
    outcome: str | None = None,
):
    if follow_up:
        date.fromisoformat(follow_up)
    store = Store()
    store.status(job_id, status, note, follow_up, interview_stage, outcome)
    output(store.history(job_id))


@applications.command("history")
@guarded
def application_history(job_id: str):
    output(Store().history(job_id))


@applications.command("draft")
@guarded
def application_draft(
    job_id: str,
    facts: str | None = typer.Option(
        None, help="Comma-separated approved fact IDs; selection/order creates a revision"
    ),
):
    store = Store()
    package = store.save_package(
        job_id, draft(store.profile(), store.job(job_id), facts.split(",") if facts else None)
    )
    output(package)


@applications.command("show")
@guarded
def application_show(job_id: str, version: int | None = None):
    output(Store().package(job_id, version))


assessment_cli = typer.Typer(help="Saved assessment contracts (deterministic, digest-bound)")
applications.add_typer(assessment_cli, name="assessment")


@assessment_cli.command("save")
@guarded
def assessment_save(
    job_id: str,
    weights: Path | None = None,
):
    """Save this job's deterministic assessment as a digest-bound contract."""
    store = Store()
    result = evaluate(store.profile(), store.job(job_id), json_file(weights) if weights else None)
    output(store.save_assessment(job_id, result))


@assessment_cli.command("verify")
@guarded
def assessment_verify(job_id: str):
    """Replay the latest saved assessment; explicit status, honest staleness."""
    output(Store().verify_assessment(job_id))


@applications.command("verify-export")
@guarded
def verify_export_file(directory: Path):
    """Check an export's artifact manifest; edits or corruption are provable."""
    result = verify_export(directory)
    output(result)
    if not result["verified"]:
        raise typer.Exit(1)


@receipts.command("add")
@guarded
def receipt_add(
    job_id: str,
    kind: str = typer.Option(
        ...,
        help="confirmation_url, confirmation_email, application_id, screenshot or portal_transcript",
    ),
    value: str | None = typer.Option(
        None, help="Receipt value, exact transcript excerpt or screenshot label"
    ),
    channel: str = typer.Option("other", help="portal, email, ats or other"),
    note: str = typer.Option("", help="Private note about where the receipt came from"),
    observed_at: str | None = typer.Option(None, help="ISO-8601 date or timestamp"),
    package_version: int | None = typer.Option(None, min=1),
    file: Path | None = typer.Option(
        None, help="Local screenshot or UTF-8 portal transcript to hash"
    ),
):
    """Store one receipt. This records evidence; it does not verify or submit anything."""
    store = Store()
    receipt = build_receipt(
        job_id=job_id,
        kind=kind,
        value=value,
        channel=channel,
        note=note,
        observed_at=observed_at,
        package_version=package_version,
        file_path=file,
    )
    saved = store.add_receipt(receipt)
    if not quiet.receipt_recorded(store, job_id):
        output(saved.model_dump())


@receipts.command("list")
@guarded
def receipt_list(job_id: str):
    output(Store().receipts(job_id))


@receipts.command("remove")
@guarded
def receipt_remove(receipt_id: int):
    output(Store().remove_receipt(receipt_id))


@applications.command("review")
@guarded
def application_review(job_id: str):
    store = Store()
    package = store.package(job_id)
    result = review(package, store.profile(), store.job(job_id))
    store.save_review(job_id, package["version"], result)
    output(result)
    if not result["passed"]:
        raise typer.Exit(1)


@applications.command("approve")
@guarded
def application_approve(
    job_id: str,
    note: str = "Candidate reviewed the displayed materials",
    yes: bool = typer.Option(False, "--yes"),
    version: int | None = typer.Option(None, min=1, help="Draft version shown to the candidate"),
):
    if yes and version is None:
        raise ValueError("Pass --version with the exact draft number you reviewed when using --yes")
    store = Store()
    package = store.package(job_id)
    from careerkit.applications import digest

    if version is not None and version != package["version"]:
        raise ValueError(
            "A different draft is current; show and review that version before approval"
        )
    expected_sha256 = digest(package)
    checks = [
        r
        for r in store.reviews(job_id, package["version"])
        if r.get("kind") == "deterministic" and r.get("package_sha256") == expected_sha256
    ]
    if not checks or not checks[-1].get("passed"):
        raise ValueError("Run applications review as a separate stage before approval")
    typer.echo(f"Draft version {package['version']}")
    typer.echo(package["resume"] + "\n" + package["cover_letter"])
    typer.echo("Review findings")
    for warning in checks[-1]["warnings"]:
        typer.echo(f"- {warning}")
    if not yes and not typer.confirm("Approve this exact resume and cover letter after review?"):
        raise typer.Abort()
    output(
        approve_review(
            store,
            job_id,
            note,
            expected_version=package["version"],
            expected_sha256=expected_sha256,
        )
    )


@applications.command("export")
@guarded
def application_export(
    job_id: str,
    max_pages: int = typer.Option(3, min=1, max=20),
    font: Path | None = None,
    version: int | None = typer.Option(None, min=1, help="Require this approved current version"),
):
    output(export_package(Store(), job_id, max_pages=max_pages, font_path=font, version=version))


@applications.command("export-data")
@guarded
def application_export_data(destination: Path):
    if destination.exists():
        raise ValueError("Destination exists; choose a new file")
    store = Store()
    data = [{**a, "history": store.history(a["job_id"])} for a in store.applications()]
    validate_storage_root(destination.absolute().parent)
    write_private(destination.absolute(), json.dumps(data, indent=2), replace=False)
    typer.echo(str(destination))


@app.command()
@guarded
def report():
    """Generate a searchable, read-only HTML snapshot; open the printed file locally."""
    typer.echo(str(make_report(Store())))


@app.command()
@guarded
def interview(job_id: str):
    """Create versioned interview prep; user notes in the same folder are never replaced."""
    from careerkit.storage import private_dir

    store = Store()
    job = store.job(job_id)
    text = prepare(store.profile(), job)
    folder = private_dir(store.root / "interviews" / job.id)
    versions = []
    for existing in folder.glob("prep-v*.md"):
        suffix = existing.stem.removeprefix("prep-v")
        if suffix.isdigit():
            versions.append(int(suffix))
    version = max(versions, default=0) + 1
    notes = folder / "notes.md"
    try:
        write_private(
            notes,
            "# Interview notes\n\nAdd research sources, STAR details, questions and mock "
            "feedback here. CareerKit never overwrites this file.\n",
            replace=False,
        )
    except FileExistsError:
        pass
    text += (
        "\n## Saved notes\n\nWrite research, STAR details and mock feedback to `notes.md` "
        "beside this file. Generated prep files are versioned and never overwritten.\n"
    )
    while True:
        path = folder / f"prep-v{version}.md"
        try:
            write_private(path, text, replace=False)
            break
        except FileExistsError:
            version += 1
    typer.echo(str(path))


@app.command()
@guarded
def backup(destination: Path):
    """Snapshot all SQLite data, including draft text and reviews (PDFs regenerable)."""
    Store().backup(destination.absolute())
    typer.echo(str(destination))


@app.command()
@guarded
def restore(source: Path):
    """Restore a CareerKit backup only into a fresh CAREERKIT_HOME."""
    from careerkit.storage import restore_backup

    typer.echo(str(restore_backup(source)))


@app.command()
@guarded
def delete(
    confirm: str = typer.Option(..., help="Type DELETE to remove this CareerKit data directory"),
):
    """Delete managed local state; does not erase exported copies or secure-wipe disks."""
    if confirm != "DELETE":
        raise ValueError("Use --confirm DELETE")
    from careerkit.storage import delete_data

    delete_data()
    typer.echo("Deleted managed CareerKit data. External backups and exports remain.")


@app.command()
@guarded
def doctor():
    """Check local storage, dependencies and PDF readiness without network access."""
    import tempfile

    from careerkit.documents import render_pdf

    store = Store()
    with store.connect() as db:
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    with tempfile.TemporaryDirectory(prefix="careerkit-doctor-", dir=store.root) as folder:
        pdf = render_pdf(
            "# Fictional Candidate\n\n## Experience\n- Python development.\n",
            Path(folder) / "check.pdf",
        )
    skills = Path.cwd() / ".agents" / "skills"
    output(
        {
            "version": __version__,
            "storage": str(store.root),
            "database": integrity,
            "pdf": pdf,
            "provider": "Public read-only providers. Network reachability was not tested.",
            "providers": {
                "greenhouse": "employer board token",
                "lever": "employer board token",
                "freehire": "public catalogue; no board token",
            },
            "skills_in_cwd": sorted(p.parent.name for p in skills.glob("*/SKILL.md")),
            "codex_binary": shutil.which("codex"),
            "api_key_required": False,
        }
    )


watch = typer.Typer(help="Monitor employers and compare search methods.", no_args_is_help=True)
app.add_typer(watch, name="watch")


@watch.command("add")
@guarded
def watch_add(provider: str, board: str, reason: str = "", source: str = "manual"):
    """Save a reviewed employer board, discovery source and project connection."""
    discovery.add_board(Store(), provider, board, reason, source)
    output({"provider": provider, "board": board})


@watch.command("follow")
@guarded
def watch_follow(url: str, reason: str = "", source: str = "manual"):
    """Follow an employer from its public ATS posting or board link."""
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    hosts = {
        "job-boards.greenhouse.io": "greenhouse",
        "boards.greenhouse.io": "greenhouse",
        "jobs.ashbyhq.com": "ashby",
        "jobs.lever.co": "lever",
        "jobs.eu.lever.co": "lever-eu",
    }
    provider = hosts.get(parts.hostname)
    if (
        not provider
        or parts.scheme != "https"
        or parts.username is not None
        or parts.password is not None
        or parts.port not in (None, 443)
    ):
        raise ValueError("Supply a direct public Greenhouse, Ashby or Lever employer board URL")
    board = parts.path.strip("/").split("/")[0]
    discovery.add_board(Store(), provider, board, reason, source)
    output({"provider": provider, "board": board})


@watch.command("list")
@guarded
def watch_list():
    with Store().connect() as db:
        output(
            [
                dict(row)
                for row in db.execute("SELECT * FROM watched_boards ORDER BY provider,board")
            ]
        )


@watch.command("refresh")
@guarded
def watch_refresh():
    """Poll public boards; print a run ID for new and changed postings."""
    output(discovery.refresh(Store()))


@watch.command("results")
@guarded
def watch_results(
    run: str,
    method: str = "profile",
    early_career: bool = typer.Option(False, help="Exclude explicitly senior or leadership titles"),
    phrase: list[str] = typer.Option(
        None, help="Additional project phrases searched in descriptions"
    ),
    route: str = "all",
    offset: int = typer.Option(0, min=0),
    limit: int = typer.Option(10, min=1, max=100),
):
    output(
        discovery.results(Store(), run, method, route, offset, limit, early_career, phrase or [])
    )


@watch.command("leads")
@guarded
def watch_leads(
    channel: str,
    url: str,
    html: Path | None = typer.Option(
        None, help="Explicit local copy of this publisher page; parsed offline"
    ),
    offset: int = typer.Option(0, min=0),
    limit: int = typer.Option(10, min=1, max=100),
):
    from careerkit.channels import discover_channel, parse_channel_html

    if html is None:
        leads = discover_channel(channel, url)
    else:
        if html.is_symlink() or not html.is_file() or html.stat().st_size > 2_000_000:
            raise ValueError("Select a regular saved HTML file under 2 MB")
        leads = parse_channel_html(channel, url, html.read_text(encoding="utf-8"))
    output({"total": len(leads), "rows": leads[offset : offset + limit]})


@watch.command("companies")
@guarded
def watch_companies(phrase: str, limit: int = typer.Option(30, min=1, max=100)):
    """Find companies through public catalogue postings mentioning a project phrase."""
    if not phrase.strip():
        raise ValueError("Provide a project phrase")
    rows = FreehireProvider().search(phrase, limit=limit)
    companies = {}
    for job in rows:
        if (
            not job.source_url
            or phrase.casefold() not in (job.title + " " + job.description).casefold()
        ):
            continue
        companies.setdefault(
            job.company,
            {
                "company": job.company,
                "role": job.title,
                "posting": job.source_url,
                "phrase": phrase,
            },
        )
    output(list(companies.values()))


if __name__ == "__main__":
    app()
