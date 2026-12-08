"""Private, offline QA of saved live postings; never approves or submits packages.

Usage: python tools/benchmark_snapshots.py SNAPSHOT_DIRECTORY PROFILE_JSON OUTPUT_DIRECTORY
OUTPUT_DIRECTORY must not already exist; the harness fails before any mutation
when it does, so an existing baseline can never be mixed with or overwritten by
a new run. The snapshot manifest contains jobs with `path` pointing to
normalized Job JSON. Use an already approved, isolated benchmark profile. All
outputs contain private data.
"""

import json
import sys
from pathlib import Path

from careerkit.applications import draft, export_package, review
from careerkit.documents import render_pdf
from careerkit.interview import prepare
from careerkit.jobs import parse_job
from careerkit.matching import evaluate
from careerkit.models import Job, Profile, Status, now
from careerkit.reports import report
from careerkit.storage import (
    Store,
    private_dir,
    restore_backup,
    validate_storage_root,
    write_private,
)

APPROVAL_REQUIRED_MESSAGE = (
    "Current package requires successful review and explicit human approval before export"
)


def _ensure_fresh_output(output: Path) -> None:
    """Fail before any mutation when ``output`` already exists or is nonempty.

    A nonempty (or otherwise existing) directory must never be reused: mixing a
    rerun into a previous baseline could hide parser/output changes and the
    later backup step rejects existing files only after state has already
    been mutated. The caller must supply a fresh private directory.
    """
    if output.exists() or output.is_symlink():
        if output.is_dir() and not output.is_symlink() and any(output.iterdir()):
            reason = "is nonempty"
        else:
            reason = "already exists"
        raise FileExistsError(
            f"Output directory {output} {reason}; choose a fresh private output directory"
        )


def unapproved_export_blocked(store: Store, job_id: str) -> bool:
    """Return True only for the exact approval-required export error.

    Any other ``ValueError`` (or error from ``export_package``) propagates so
    unrelated renderer/storage/profile failures are recorded as job errors
    instead of inflating the approval-guard metric.
    """
    try:
        export_package(store, job_id)
    except ValueError as exc:
        if str(exc) != APPROVAL_REQUIRED_MESSAGE:
            raise
        return True
    return False


def run(snapshots: Path, profile_path: Path, output: Path) -> dict:
    # F14: reject existing/nonempty output before creating any state, and read
    # inputs before mutation so a bad profile/manifest leaves no partial run.
    output = validate_storage_root(output)
    _ensure_fresh_output(output)
    profile = Profile.model_validate_json(profile_path.read_text())
    manifest = json.loads((snapshots / "manifest.json").read_text())
    private_dir(output)
    store = Store(output / "state")
    store.save_profile(profile)
    results = []
    resume_variants = set()
    for item in manifest["jobs"]:
        baseline = Job.model_validate_json(Path(item["path"]).read_text())
        job = baseline
        if manifest.get("normalization") != "current-provider":
            # Historical snapshots intentionally exercise today's plain-text parser.
            # Live snapshots already contain the provider's heading/list extraction.
            parsed = parse_job(baseline.description, baseline.title, baseline.company)
            job = baseline.model_copy(
                update={
                    k: getattr(parsed, k)
                    for k in ("required", "preferred", "responsibilities", "warnings")
                }
            )
        job, _ = store.save_job(job)
        row = {
            "id": job.id,
            "title": job.title,
            "company": job.company,
            "url": job.source_url,
            "retrieved_at": job.retrieved_at,
            "baseline_required": len(baseline.required),
            "required": len(job.required),
            "preferred": len(job.preferred),
            "responsibilities": len(job.responsibilities),
        }
        try:
            folder = output / "drafts" / job.id
            evaluation = evaluate(profile, job)
            row["score"] = evaluation["score"]
            row["partial_matches"] = len(evaluation["partial_matches"])
            row["score_reproducible"] = evaluation == evaluate(profile, job)
            store.save_evaluation(job.id, evaluation)
            row["deduplicated"] = not store.save_job(job)[1]
            package = store.save_package(job.id, draft(profile, job))
            resume_variants.add(package["resume"])
            findings = review(package, profile, job)
            store.save_review(job.id, package["version"], findings)
            row["grounding_passed"] = findings["passed"]
            write_private(folder / "package.json", json.dumps(package, indent=2))
            write_private(folder / "review.json", json.dumps(findings, indent=2))
            write_private(folder / "interview.md", prepare(profile, job))
            for kind in ("resume", "cover_letter"):
                write_private(folder / f"{kind}.md", package[kind])
                # Renderer QA only: these are private UNAPPROVED drafts, not exports.
                row[kind + "_pdf"] = render_pdf(
                    "# UNAPPROVED BENCHMARK DRAFT\n\n" + package[kind],
                    folder / f"{kind}-UNAPPROVED.pdf",
                    max_pages=3,
                )
            row["unapproved_export_blocked"] = unapproved_export_blocked(store, job.id)
            store.status(job.id, Status.drafting, note="Live-job benchmark only; not submitted")
            reopened = Store(store.root)
            row["persistence"] = (
                reopened.package(job.id) == package and len(reopened.history(job.id)) >= 2
            )
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        results.append(row)
        write_private(output / "results.json", json.dumps({"at": now(), "jobs": results}, indent=2))
    report(store)
    backup = output / "backup.sqlite3"
    store.backup(backup)
    restore_backup(backup, output / "restored")
    summary = {
        "at": now(),
        "jobs": results,
        "restored_count": len(Store(output / "restored").jobs()),
        "resume_variants": len(resume_variants),
        "submission_count": 0,
        "scope": "Private benchmark using previously approved evidence. No package approvals.",
    }
    write_private(output / "results.json", json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    result = run(*(Path(arg) for arg in sys.argv[1:]))
    print(json.dumps({k: v for k, v in result.items() if k != "jobs"}, indent=2))
    print("Packages:", len(result["jobs"]), "Failures:", sum("error" in j for j in result["jobs"]))
