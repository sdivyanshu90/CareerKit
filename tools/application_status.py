"""Report the verification/submission state of assisted application runs.

Read-only reporter over one or more fresh-batch directories (or the target
root). It prints a table and writes a JSON summary but never creates, edits or
deletes a receipt. It reconciles the receipt ledger (goal-progress.json
``recorded_applied``) against the receipts actually on disk and flags any
mismatch.

Counting rules enforced here (mirroring docs/operating-rules.md):
  * Only a unique employer confirmation counts as applied.
  * Attempts never count.
  * One receipt per application.

Usage:
  python tools/application_status.py [BATCH_DIR_OR_TARGET_ROOT ...]
  python tools/application_status.py --out /path/to/report.json
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from platformdirs import user_data_path

from careerkit.batch_progress import live_progress
from careerkit.storage import validate_storage_root, write_private

DEFAULT_STORAGE = user_data_path("careerkit-actual-applications", appauthor=False)
TARGET_DIR = "target30-new"

RECEIPT_SUFFIX = "-receipt.json"
ATTEMPT_SUFFIX = "-attempt.json"
CONFIRMED_STATUS = "employer_confirmed"
ATTEMPT_STATUS = "attempt_without_receipt"

# Blocker text -> one of the five stop-reason classes. Order matters: the
# first matching rule wins, so specific phrases precede generic ones.
BLOCKER_CLASS_RULES = (
    ("captcha", "captcha"),
    ("sign-in required", "account"),
    ("verification code", "account"),
    ("attestation wording", "consent"),
    ("certification", "consent"),
    ("consented value", "no-value"),
    ("navigation failed", "flow-bug"),
    ("no submit control", "flow-bug"),
    ("form still present", "flow-bug"),
    ("submit failed", "flow-bug"),
    ("engine error", "flow-bug"),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def slug_key(slug: str) -> str:
    """The receipt filename key used by tools/record_fresh_receipt.py."""
    return hashlib.sha256(slug.encode()).hexdigest()[:12]


def classify_blocker(text: str) -> str:
    """Map a blocker string from evidence/results.json to a stop-reason class."""
    lowered = (text or "").casefold()
    for marker, cls in BLOCKER_CLASS_RULES:
        if marker in lowered:
            return cls
    return "unknown"


def classify_record(record: dict) -> dict:
    """Summarise one evidence/results.json record (privacy-safe)."""
    blockers = list(record.get("blockers") or [])
    classes = []
    for blocker in blockers:
        cls = classify_blocker(blocker)
        if cls not in classes:
            classes.append(cls)
    submitted = bool(record.get("submitted"))
    return {
        "slug": record.get("slug", ""),
        "company": record.get("company", ""),
        "role": record.get("role", ""),
        "submitted": submitted,
        "confirmation_url": record.get("confirmation_url"),
        "blockers": blockers,
        "blocker_classes": classes,
        "primary_class": classes[0] if classes else None,
    }


def read_manifest(batch_dir: Path) -> list[dict]:
    path = batch_dir / "packages" / "manifest.json"
    if not path.is_file():
        return []
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return []


def read_answer_sheets(batch_dir: Path) -> dict[str, dict]:
    sheets: dict[str, dict] = {}
    packages = batch_dir / "packages"
    if not packages.is_dir():
        return sheets
    for path in sorted(packages.glob("*-answer-sheet.json")):
        slug = path.name[: -len("-answer-sheet.json")]
        try:
            sheets[slug] = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
    return sheets


def read_results(batch_dir: Path) -> list[dict] | None:
    path = batch_dir / "evidence" / "results.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def read_ledger(target_root: Path) -> dict:
    path = target_root / "goal-progress.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def read_receipts(target_root: Path) -> dict:
    """Return the confirmed receipts and attempt files found on disk."""
    receipts_dir = target_root / "receipts"
    receipts: list[dict] = []
    attempts: list[dict] = []
    if not receipts_dir.is_dir():
        return {"receipts": receipts, "attempts": attempts}
    for path in sorted(receipts_dir.glob(f"*{RECEIPT_SUFFIX}")):
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("status") == CONFIRMED_STATUS:
            receipts.append(data)
    for path in sorted(receipts_dir.glob(f"*{ATTEMPT_SUFFIX}")):
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("status") == ATTEMPT_STATUS:
            attempts.append(data)
    return {"receipts": receipts, "attempts": attempts}


def analyze_batch(batch_dir: Path) -> dict:
    """Build a privacy-safe summary for one batch directory."""
    manifest = read_manifest(batch_dir)
    sheets = read_answer_sheets(batch_dir)
    results = read_results(batch_dir)

    kits: list[dict] = []
    link_counts: dict[str, int] = {}
    for entry in manifest:
        slug = entry.get("slug", "")
        sheet = sheets.get(slug, {})
        link_status = sheet.get("link_status", "unknown")
        link_counts[link_status] = link_counts.get(link_status, 0) + 1
        kits.append(
            {
                "slug": slug,
                "company": entry.get("company", ""),
                "role": entry.get("role", ""),
                "host": sheet.get("host", ""),
                "link_status": link_status,
            }
        )

    manifest_slugs = {entry.get("slug") for entry in manifest}
    result_by_slug = {}
    if results is not None:
        for row in results:
            result_by_slug[row.get("slug", "")] = row

    submitted = []
    attempts = []
    per_kit = []
    for kit in kits:
        slug = kit["slug"]
        row = result_by_slug.get(slug)
        detail = {
            "slug": slug,
            "company": kit["company"],
            "role": kit["role"],
            "link_status": kit["link_status"],
            "status": "prepared",
            "confirmation_url": None,
            "blockers": [],
            "blocker_classes": [],
            "primary_class": None,
        }
        if row is not None:
            summary = classify_record(row)
            detail["blockers"] = summary["blockers"]
            detail["blocker_classes"] = summary["blocker_classes"]
            detail["primary_class"] = summary["primary_class"]
            if summary["submitted"]:
                detail["status"] = "submitted"
                detail["confirmation_url"] = summary["confirmation_url"]
                submitted.append(summary)
            else:
                detail["status"] = "attempted"
                attempts.append(summary)
        per_kit.append(detail)

    missing_results = manifest_slugs - set(result_by_slug)
    extra_results = set(result_by_slug) - manifest_slugs

    return {
        "name": batch_dir.name,
        "directory": str(batch_dir),
        "kits_prepared": len(manifest),
        "link_verified": link_counts,
        "applications_submitted": len(submitted),
        "submitted": submitted,
        "attempts_recorded": len(attempts),
        "attempts": attempts,
        "has_results": results is not None,
        "results_records": len(result_by_slug),
        "kits_without_results_record": sorted(missing_results),
        "results_without_manifest_entry": sorted(extra_results),
        "per_kit": per_kit,
    }


def reconcile(ledger: dict, receipts: list[dict]) -> dict:
    """Compare ledger recorded_applied against receipts actually on disk."""
    recorded_applied = int(ledger.get("recorded_applied", 0))
    target_total = int(ledger.get("target_total", 0))
    applied_entries = ledger.get("applied") or []
    ledger_slugs = {entry.get("slug") for entry in applied_entries if entry.get("slug")}
    receipt_slugs = {receipt.get("slug") for receipt in receipts if receipt.get("slug")}

    receipts_on_disk = len(receipts)
    issues = []
    if recorded_applied != receipts_on_disk:
        issues.append(
            {
                "type": "count-mismatch",
                "message": (
                    f"ledger recorded_applied={recorded_applied} but "
                    f"{receipts_on_disk} receipt(s) on disk"
                ),
                "recorded_applied": recorded_applied,
                "receipts_on_disk": receipts_on_disk,
            }
        )
    for slug in sorted(receipt_slugs - ledger_slugs):
        issues.append(
            {
                "type": "receipt-without-count",
                "message": f"receipt on disk for '{slug}' has no ledger entry",
                "slug": slug,
            }
        )
    for slug in sorted(ledger_slugs - receipt_slugs):
        issues.append(
            {
                "type": "count-without-receipt",
                "message": f"ledger counts '{slug}' but no receipt is on disk",
                "slug": slug,
            }
        )
    return {
        "target_total": target_total,
        "recorded_applied": recorded_applied,
        "remaining": int(ledger.get("remaining", max(0, target_total - recorded_applied))),
        "receipts_on_disk": receipts_on_disk,
        "ledger_slugs": sorted(ledger_slugs),
        "receipt_slugs": sorted(receipt_slugs),
        "mismatch": bool(issues),
        "issues": issues,
    }


def is_batch_dir(path: Path) -> bool:
    return (path / "packages").is_dir()


def is_target_root(path: Path) -> bool:
    return (path / "goal-progress.json").is_file()


def resolve_inputs(paths: list[Path], storage: Path) -> tuple[list[Path], Path]:
    """Resolve positional args into (batch dirs, target root)."""
    if not paths:
        paths = [storage / TARGET_DIR]
    batches: list[Path] = []
    target_root: Path | None = None
    for raw in paths:
        path = raw.expanduser()
        if not path.is_dir():
            raise SystemExit(f"not a directory: {path}")
        fresh_children = sorted(
            child for child in path.glob("fresh-batch-*") if is_batch_dir(child)
        )
        # A target root has goal-progress.json and/or fresh-batch-* children.
        if is_target_root(path) or fresh_children or path.name == TARGET_DIR:
            if target_root is None:
                target_root = path
            for batch in fresh_children:
                if batch not in batches:
                    batches.append(batch)
        elif is_batch_dir(path) and path.name.startswith("fresh-batch-"):
            batches.append(path)
            if target_root is None:
                target_root = path.parent
        else:
            raise SystemExit(f"not a batch directory or target root: {path}")
    if target_root is None:
        raise SystemExit("could not determine target root from inputs")
    return batches, target_root


def build_report(batches: list[Path], target_root: Path) -> dict:
    ledger = read_ledger(target_root)
    receipts_data = read_receipts(target_root)
    receipts = receipts_data["receipts"]
    attempts = receipts_data["attempts"]
    batch_summaries = [analyze_batch(batch) for batch in batches]
    return {
        "generated_at": _now(),
        "target_root": str(target_root),
        "ledger": reconcile(ledger, receipts),
        "attempt_files_on_disk": len(attempts),
        "batches": batch_summaries,
    }


def _fmt_row(headers: list[str], widths: list[int], values: list[str]) -> str:
    cells = []
    for value, width in zip(values, widths):
        cells.append(str(value).ljust(width))
    return "  ".join(cells).rstrip()


def render_report(report: dict) -> str:
    lines: list[str] = []
    ledger = report["ledger"]
    lines.append("=== Receipt ledger ===")
    lines.append(
        f"target {ledger['target_total']} | recorded_applied {ledger['recorded_applied']}"
        f" | receipts_on_disk {ledger['receipts_on_disk']}"
        f" | remaining {ledger['remaining']}"
        f" | attempt_files_on_disk {report['attempt_files_on_disk']}"
    )
    if ledger["mismatch"]:
        lines.append(f"RECONCILIATION MISMATCH ({len(ledger['issues'])} issue(s)):")
        for issue in ledger["issues"]:
            lines.append(f"  - [{issue['type']}] {issue['message']}")
    else:
        lines.append("reconciliation: OK (ledger count matches receipts on disk)")

    for batch in report["batches"]:
        lv = batch["link_verified"]
        lines.append("")
        lines.append(f"=== {batch['name']} ===")
        lines.append(
            f"kits_prepared {batch['kits_prepared']}"
            f" | live {lv.get('live', 0)}"
            f" | gated-review {lv.get('gated-review', 0)}"
            f" | unreachable {lv.get('unreachable', 0)}"
            f" | submitted {batch['applications_submitted']}"
            f" | attempts {batch['attempts_recorded']}"
        )
        if not batch["has_results"]:
            lines.append("no evidence/results.json present (batch not yet run)")
        elif batch["kits_without_results_record"]:
            lines.append(
                f"note: {len(batch['kits_without_results_record'])} kit(s) have no "
                "results.json record (not attempted this run)"
            )
        if batch["results_without_manifest_entry"]:
            lines.append(
                f"note: results.json has {len(batch['results_without_manifest_entry'])} "
                "record(s) with no manifest entry"
            )

        headers = ["slug", "company", "status", "class", "stop reason / confirmation"]
        rows = []
        for kit in batch["per_kit"]:
            if kit["status"] == "submitted":
                detail = kit["confirmation_url"] or "submitted"
            elif kit["status"] == "attempted":
                detail = " | ".join(kit["blockers"]) or "(stopped, no blocker text)"
            else:
                detail = "(prepared; not attempted)"
            rows.append(
                [
                    kit["slug"][:34],
                    kit["company"][:24],
                    kit["status"],
                    kit["primary_class"] or "-",
                    detail[:78],
                ]
            )
        widths = [
            max(len(headers[i]), *(len(r[i]) for r in rows)) if rows else len(headers[i])
            for i in range(len(headers))
        ]
        lines.append(_fmt_row(headers, widths, headers))
        for row in rows:
            lines.append(_fmt_row(headers, widths, row))
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "paths",
        nargs="*",
        help="Explicit live checkpoint or legacy batch directories",
    )
    parser.add_argument("--storage", default=str(DEFAULT_STORAGE))
    parser.add_argument(
        "--out", default="", help="JSON output path (default: <target>/application-status.json)"
    )
    args = parser.parse_args()

    storage = Path(args.storage)
    paths = [Path(p).expanduser() for p in args.paths]
    if not paths and not (storage / "progress.json").is_file():
        checkpoints = sorted(storage.glob("fresh-*/progress.json"))
        if checkpoints:
            paths = [checkpoints[-1].parent]
    if not paths and (storage / "progress.json").is_file():
        paths = [storage]
    live = [path for path in paths if (path / "progress.json").is_file()]
    if live:
        if len(paths) != 1:
            parser.error("Select one live checkpoint at a time")
        target_root = live[0]
        report = live_progress(target_root)
        prefix = ""
        if goal := report.get("board_goal"):
            print(
                f"Job-board goal: {goal['confirmed']}/{goal['target']} confirmed | "
                f"{goal['remaining']} remaining"
            )
            prefix = "All channels: "
        print(
            f"{prefix}{report['submitted']}/{report['target']} submitted | "
            f"{report['confirmed']} employer-confirmed | "
            f"{report['sent_awaiting_acknowledgement']} sent awaiting acknowledgement | "
            f"{report['remaining']} remaining"
        )
        for issue in report["issues"]:
            print(f"Evidence issue: {issue}")
        mismatch = bool(report["issues"])
    else:
        batches, target_root = resolve_inputs(paths, storage)
        report = build_report(batches, target_root)
        print(render_report(report))
        mismatch = report["ledger"]["mismatch"]

    out_path = Path(args.out) if args.out else target_root / "application-status.json"
    validate_storage_root(out_path.parent)
    if out_path.exists() and out_path.name != "application-status.json":
        parser.error("Choose a new report path to preserve existing evidence")
    write_private(out_path, json.dumps(report, indent=2))
    print(f"\nwrote {out_path}")
    return int(mismatch)


if __name__ == "__main__":
    raise SystemExit(main())
